import { useEffect, useEffectEvent, useRef, useState } from 'react'

import type { OperationalSessionRecord, PosCartItem } from '../types/models'
import { showWarningToast } from './alerts'
import { absorbOperationalSession, getOperationalSessions, saveOperationalSessions } from './api'
import { plainText, samePhone } from './customers'

export interface Session {
  id: string
  label: string
  clientName?: string
  customerId?: string
  vehicleId?: string
  responsibleId?: string
  status?: 'open' | 'waiting' | 'in_progress' | 'paused' | 'ready' | 'awaiting_payment'
  phone?: string
  vehiclePlate?: string
  items: PosCartItem[]
  discount: number
  created_at: number
}

export type DeptKind = 'bar' | 'barbershop' | 'carwash'

const LABELS: Record<DeptKind, string> = { bar: 'Mesa', barbershop: 'Cadeira', carwash: 'Viatura' }

function gid(_dept: string) { return crypto.randomUUID() }

function extractMaxN(sessions: Session[], prefix: string): number {
  let max = sessions.length
  for (const s of sessions) {
    const m = s.label.match(new RegExp(`^${prefix} (\\d+)$`))
    if (m) max = Math.max(max, parseInt(m[1], 10))
  }
  return max + 1
}

interface StoredData {
  sessions: Session[]
  activeId: string
}

function load(dept: DeptKind): StoredData {
  try {
    const raw = localStorage.getItem(`dept-sessions-${dept}`)
    if (raw) {
      const parsed = JSON.parse(raw) as StoredData
      if (Array.isArray(parsed?.sessions) && parsed.sessions.length > 0) {
        // Ensure discount field exists (migration for old data)
        const sessions = parsed.sessions.map((s) => ({ ...s, discount: s.discount ?? 0 }))
        return { sessions, activeId: parsed.activeId ?? sessions[0].id }
      }
    }
  } catch {}
  const id = gid(dept)
  const first: Session = {
    id,
    label: `${LABELS[dept]} 1`,
    items: [],
    discount: 0,
    created_at: Date.now(),
  }
  return { sessions: [first], activeId: id }
}

function save(dept: DeptKind, data: StoredData) {
  try {
    localStorage.setItem(`dept-sessions-${dept}`, JSON.stringify(data))
  } catch {}
}

const focusKey = (dept: DeptKind) => `dept-focus-${dept}`

/** Conta que deve ficar selecionada quando o módulo abrir (por exemplo, vinda da agenda). */
export function focusSession(dept: DeptKind, sessionId: string) {
  sessionStorage.setItem(focusKey(dept), sessionId)
}

/** Envios em curso: quem abrir o módulo a seguir espera por eles antes de ler o servidor. */
const savesInFlight = new Map<DeptKind, Promise<unknown>>()

/** Conta aberta noutro departamento, lida do servidor: pode ter sido aberta noutro computador. */
export interface OpenAccount {
  id: string
  dept: DeptKind
  label: string
  clientName: string
  customerId?: string
  phone: string
  vehiclePlate: string
  itemCount: number
  total: number
}

const OTHERS_REFRESH_MS = 15000

function fromRecord(record: OperationalSessionRecord): Session {
  return {
    id: record.id,
    label: record.label,
    clientName: record.client_name || undefined,
    customerId: record.customer || undefined,
    vehicleId: record.vehicle || undefined,
    responsibleId: record.responsible || undefined,
    status: record.status === 'completed' || record.status === 'cancelled' ? 'open' : record.status,
    phone: record.phone || undefined,
    vehiclePlate: record.vehicle_plate || undefined,
    items: record.items ?? [],
    discount: Number(record.discount_amount),
    created_at: new Date(record.created_at).getTime(),
  }
}

function sessionTotal(s: Session) {
  const sub = s.items.reduce((t, i) => t + i.price * i.quantity, 0)
  return Math.max(0, sub - s.discount)
}

function sessionSubtotal(s: Session) {
  return s.items.reduce((t, i) => t + i.price * i.quantity, 0)
}

export function useSessionManager(dept: DeptKind, accessToken?: string | null) {
  const initial = useRef(load(dept))
  const counterRef = useRef(extractMaxN(initial.current.sessions, LABELS[dept]))

  const [sessions, setSessions] = useState<Session[]>(initial.current.sessions)
  const [activeId, setActiveId] = useState<string>(initial.current.activeId)
  const hydrated = useRef(false)
  const sessionsRef = useRef(sessions)
  const knownIds = useRef(new Set(sessions.map((session) => session.id)))
  const closedIds = useRef(new Set<string>())
  const pendingSave = useRef<(() => void) | null>(null)
  const warned = useRef(false)
  const pushRef = useRef<() => void>(() => undefined)
  const [others, setOthers] = useState<OpenAccount[]>([])
  const [othersRevision, setOthersRevision] = useState(0)

  useEffect(() => {
    if (!accessToken) return
    let cancelled = false
    void (savesInFlight.get(dept) ?? Promise.resolve())
      .then(() => getOperationalSessions(accessToken, dept))
      .then((records) => {
        if (cancelled) return
        if (records.length > 0) {
          const restored = records.map(fromRecord)
          setSessions(restored)
          const restoredIds = new Set(restored.map((session) => session.id))
          knownIds.current = restoredIds
          const focused = sessionStorage.getItem(focusKey(dept))
          sessionStorage.removeItem(focusKey(dept))
          setActiveId((current) => [focused, current].find((id) => id && restoredIds.has(id)) ?? restored[0].id)
          counterRef.current = extractMaxN(restored, LABELS[dept])
        }
        hydrated.current = true
        // Sem contas no servidor, as que ficaram neste ecrã são confirmadas: podem já ter sido pagas.
        if (records.length === 0) pushRef.current()
      })
      .catch(() => { hydrated.current = true })
    return () => { cancelled = true }
  }, [accessToken, dept])

  /** Contas que o servidor já dá como fechadas: foram pagas ou juntas noutro ecrã. */
  const dropSessions = useEffectEvent((gone: Session[]) => {
    const here = gone.filter((session) => sessionsRef.current.some((item) => item.id === session.id))
    if (here.length === 0) return
    here.forEach((session) => closeSession(session.id))
    const withItems = here.filter((session) => session.items.length > 0).map((session) => session.label)
    if (withItems.length > 0) void showWarningToast(`${withItems.join(', ')}: conta já paga ou junta noutro ecrã.`)
  })

  // Persist on every change
  useEffect(() => {
    sessionsRef.current = sessions
    save(dept, { sessions, activeId })
    const ids = new Set(sessions.map((session) => session.id))
    for (const id of knownIds.current) if (!ids.has(id)) closedIds.current.add(id)
    knownIds.current = ids
    if (!accessToken) return
    const push = () => {
      pendingSave.current = null
      const closing = [...closedIds.current]
      const previous = savesInFlight.get(dept) ?? Promise.resolve()
      const current: Promise<unknown> = previous
        .then(() => saveOperationalSessions(accessToken, dept, sessions.map((session) => ({
          id: session.id,
          label: session.label,
          client_name: session.clientName ?? '',
          customer_id: session.customerId ?? null,
          vehicle_id: session.vehicleId ?? null,
          responsible_id: session.responsibleId ?? null,
          phone: session.phone ?? '',
          vehicle_plate: session.vehiclePlate ?? '',
          items: session.items,
          discount_amount: session.discount,
          status: session.status ?? 'open',
        })), closing))
        .then((records) => {
          const active = new Set(records.map((record) => record.id))
          const gone = sessions.filter((session) => !active.has(session.id))
          if (gone.length > 0) dropSessions(gone)
          closing.forEach((id) => closedIds.current.delete(id))
          warned.current = false
        })
        .catch(() => {
          if (!warned.current) void showWarningToast('As contas abertas ainda não foram guardadas no servidor.')
          warned.current = true
        })
        .finally(() => {
          if (savesInFlight.get(dept) === current) savesInFlight.delete(dept)
        })
      savesInFlight.set(dept, current)
    }
    pushRef.current = push
    if (!hydrated.current) return
    pendingSave.current = push
    const timer = window.setTimeout(push, 400)
    return () => window.clearTimeout(timer)
  }, [accessToken, dept, sessions, activeId])

  // Ao sair do módulo, a última alteração não pode ficar por enviar.
  useEffect(() => () => pendingSave.current?.(), [])

  // Contas abertas nos outros departamentos, para juntar sem sair daqui.
  useEffect(() => {
    if (!accessToken) return
    let cancelled = false
    const refresh = () => {
      const departments = (Object.keys(LABELS) as DeptKind[]).filter((item) => item !== dept)
      void Promise.all(departments.map(async (item) => {
        await savesInFlight.get(item)
        return getOperationalSessions(accessToken, item)
      })).then((groups) => {
        if (cancelled) return
        setOthers(groups.flat().filter((record) => record.items.length > 0).map((record) => ({
          id: record.id,
          dept: record.department,
          label: record.label,
          clientName: record.client_name ?? '',
          customerId: record.customer || undefined,
          phone: record.phone ?? '',
          vehiclePlate: record.vehicle_plate ?? '',
          itemCount: record.items.length,
          total: sessionTotal(fromRecord(record)),
        })))
      }).catch(() => undefined)
    }
    refresh()
    const timer = window.setInterval(refresh, OTHERS_REFRESH_MS)
    return () => { cancelled = true; window.clearInterval(timer) }
  }, [accessToken, dept, othersRevision])

  const active = sessions.find((s) => s.id === activeId) ?? sessions[0]

  function addSession(extra?: Partial<Omit<Session, 'id' | 'created_at' | 'items' | 'discount'>>) {
    const n = counterRef.current++
    const s: Session = {
      id: gid(dept),
      label: extra?.label ?? `${LABELS[dept]} ${n}`,
      items: [],
      discount: 0,
      created_at: Date.now(),
      ...extra,
    }
    setSessions((prev) => [...prev, s])
    setActiveId(s.id)
    return s.id
  }

  function closeSession(id: string) {
    if (!sessionsRef.current.some((session) => session.id === id)) return
    let next = sessionsRef.current.filter((session) => session.id !== id)
    if (next.length === 0) {
      next = [{ id: gid(dept), label: `${LABELS[dept]} 1`, items: [], discount: 0, created_at: Date.now() }]
      counterRef.current = 2
    }
    sessionsRef.current = next
    setSessions(next)
    setActiveId((current) => (next.some((session) => session.id === current) ? current : next[0].id))
  }

  function renameSession(id: string, label: string) {
    setSessions((prev) => prev.map((s) => (s.id === id ? { ...s, label } : s)))
  }

  function setMeta(id: string, meta: Partial<Pick<Session, 'clientName' | 'customerId' | 'phone' | 'vehicleId' | 'vehiclePlate' | 'responsibleId' | 'status'>>) {
    setSessions((prev) => prev.map((s) => (s.id === id ? { ...s, ...meta } : s)))
  }

  function setDiscount(id: string, discount: number) {
    setSessions((prev) =>
      prev.map((s) => (s.id === id ? { ...s, discount: Math.max(0, discount) } : s)),
    )
  }

  function addItem(sessionId: string, incoming: PosCartItem) {
    setSessions((prev) =>
      prev.map((s) => {
        if (s.id !== sessionId) return s
        const key = incoming.product_id ?? incoming.service_id ?? incoming.label
        const existing = s.items.find(
          (i) => (i.product_id ?? i.service_id ?? i.label) === key,
        )
        if (existing) {
          return {
            ...s,
            items: s.items.map((i) =>
              i.uid === existing.uid ? { ...i, quantity: i.quantity + 1 } : i,
            ),
          }
        }
        const newItem: PosCartItem = { ...incoming, uid: `${sessionId}-${key}-${Date.now()}` }
        return { ...s, items: [...s.items, newItem] }
      }),
    )
  }

  function adjustQty(sessionId: string, uid: string, delta: number) {
    setSessions((prev) =>
      prev.map((s) => {
        if (s.id !== sessionId) return s
        return {
          ...s,
          items: s.items
            .map((i) => (i.uid === uid ? { ...i, quantity: i.quantity + delta } : i))
            .filter((i) => i.quantity > 0),
        }
      }),
    )
  }

  function removeItem(sessionId: string, uid: string) {
    setSessions((prev) =>
      prev.map((s) =>
        s.id !== sessionId ? s : { ...s, items: s.items.filter((i) => i.uid !== uid) },
      ),
    )
  }

  function splitSession(sessionId: string, uids: string[]) {
    if (uids.length === 0) return
    const source = sessions.find((s) => s.id === sessionId)
    if (!source) return
    const moving = source.items.filter((i) => uids.includes(i.uid))
    const staying = source.items.filter((i) => !uids.includes(i.uid))
    const n = counterRef.current++
    const newId = gid(dept)
    setSessions((prev) => [
      ...prev.map((s) => (s.id === sessionId ? { ...s, items: staying } : s)),
      { id: newId, label: `${LABELS[dept]} ${n}`, items: moving.map((i) => ({ ...i, uid: `sp-${i.uid}` })), discount: 0, created_at: Date.now() },
    ])
    setActiveId(newId)
  }

  /** Junta outras contas, deste ou de outro departamento, à conta indicada. É o servidor que as soma e fecha. */
  async function mergeSessions(targetId: string, sourceIds: string[]) {
    if (!accessToken) throw new Error('Sessão expirada.')
    pushRef.current()
    await savesInFlight.get(dept)
    for (const sourceId of sourceIds) {
      const merged = fromRecord(await absorbOperationalSession(accessToken, targetId, sourceId))
      const next = sessionsRef.current
        .filter((session) => session.id !== sourceId)
        .map((session) => (session.id === targetId ? { ...merged, created_at: session.created_at } : session))
      sessionsRef.current = next
      setSessions(next)
      setOthers((prev) => prev.filter((account) => account.id !== sourceId))
    }
    setActiveId(targetId)
    setOthersRevision((current) => current + 1)
  }

  // Mesmo cliente gravado ou, sem ficha, o mesmo telefone ou o mesmo nome.
  const related = others.filter((account) => {
    if (active.customerId && account.customerId) return active.customerId === account.customerId
    const name = plainText(active.clientName ?? '')
    return samePhone(active.phone, account.phone) || (name.length > 1 && name === plainText(account.clientName))
  })

  return {
    sessions,
    activeId,
    active,
    setActiveId,
    addSession,
    closeSession,
    renameSession,
    setMeta,
    setDiscount,
    addItem,
    adjustQty,
    removeItem,
    splitSession,
    mergeSessions,
    others,
    related,
    sessionTotal,
    sessionSubtotal,
  }
}
