import { useEffect, useState } from 'react'

import { getAccountHistory } from '../../lib/api'
import { plainText } from '../../lib/customers'
import { errorMessage, formatCurrency, toDateInput, toNumber } from '../../lib/formatters'
import type { DeptKind } from '../../lib/useSessionManager'
import type { AccountHistoryEntry } from '../../types/models'
import './account-history.css'

interface Props {
  accessToken: string
  department: DeptKind
  /** Volta a uma conta ainda aberta. */
  onOpen: (accountId: string) => void
  onMarkAsPaid: (saleId: string, method: string) => Promise<void>
  onClose: () => void
}

type State = AccountHistoryEntry['state']
const STATE_LABEL: Record<State, string> = {
  open: 'Por fechar', debt: 'Em dívida', paid: 'Paga', cancelled: 'Cancelada', merged: 'Junta a outra',
}
const FILTERS: Array<['all' | State, string]> = [
  ['all', 'Todas'], ['open', 'Por fechar'], ['debt', 'Em dívida'], ['paid', 'Pagas'], ['cancelled', 'Canceladas'], ['merged', 'Juntas'],
]
const DEPT_LABEL: Record<DeptKind, string> = { bar: 'Bar', barbershop: 'Barbershop', carwash: 'Carwash' }
const METHOD_LABEL: Record<string, string> = { cash: 'Dinheiro', card: 'Cartão', mpesa: 'M-Pesa', transfer: 'Transferência', other: 'Outro' }
const PERIODS: Array<[string, string]> = [['today', 'Hoje'], ['yesterday', 'Ontem'], ['week', '7 dias'], ['month', 'Este mês'], ['last-month', 'Mês passado']]

function periodDates(period: string): [string, string] {
  const now = new Date()
  const at = (year: number, month: number, day: number) => toDateInput(new Date(year, month, day))
  const [year, month, day] = [now.getFullYear(), now.getMonth(), now.getDate()]
  if (period === 'yesterday') return [at(year, month, day - 1), at(year, month, day - 1)]
  if (period === 'week') return [at(year, month, day - 6), at(year, month, day)]
  if (period === 'month') return [at(year, month, 1), at(year, month, day)]
  if (period === 'last-month') return [at(year, month - 1, 1), at(year, month, 0)]
  return [at(year, month, day), at(year, month, day)]
}

const sum = (entries: AccountHistoryEntry[], value: (entry: AccountHistoryEntry) => string) =>
  entries.reduce((total, entry) => total + toNumber(value(entry)), 0)
const time = (value: string) => new Date(value).toLocaleTimeString('pt-MZ', { hour: '2-digit', minute: '2-digit' })
const longDay = (value: string) => new Date(value).toLocaleDateString('pt-PT', { weekday: 'long', day: 'numeric', month: 'long' })

export function AccountHistory({ accessToken, department, onOpen, onMarkAsPaid, onClose }: Props) {
  const [[from, to], setRange] = useState(() => periodDates('today'))
  const [filter, setFilter] = useState<'all' | State>('all')
  const [query, setQuery] = useState('')
  const [openId, setOpenId] = useState('')
  const [method, setMethod] = useState('Dinheiro')
  const [busy, setBusy] = useState(false)
  const [revision, setRevision] = useState(0)
  const [error, setError] = useState('')
  const [data, setData] = useState<{ key: string; entries: AccountHistoryEntry[]; truncated: boolean } | null>(null)

  const key = `${department}|${from}|${to}|${revision}`
  useEffect(() => {
    let cancelled = false
    getAccountHistory(accessToken, department, from, to)
      .then((result) => { if (!cancelled) { setData({ key, entries: result.results, truncated: result.truncated }); setError('') } })
      .catch((reason: unknown) => { if (!cancelled) setError(errorMessage(reason)) })
    return () => { cancelled = true }
  }, [accessToken, department, from, to, key])

  const text = plainText(query)
  const matching = (data?.entries ?? []).filter((entry) => !text || plainText(
    [entry.label, entry.customer, entry.phone, entry.receipt_number, entry.responsible, ...entry.items.map((item) => item.label)].join(' '),
  ).includes(text))
  const visible = matching.filter((entry) => filter === 'all' || entry.state === filter)
  const ofState = (state: State) => matching.filter((entry) => entry.state === state)
  const received = [...ofState('paid'), ...ofState('debt')]

  const groups = new Map<string, AccountHistoryEntry[]>()
  for (const entry of visible) {
    const group = entry.state === 'open' ? 'Por fechar' : longDay(entry.at)
    groups.set(group, [...(groups.get(group) ?? []), entry])
  }
  const ordered = [...groups].sort(([a], [b]) => Number(b === 'Por fechar') - Number(a === 'Por fechar'))

  async function receive(entry: AccountHistoryEntry) {
    setBusy(true)
    setError('')
    try {
      await onMarkAsPaid(entry.id, method)
      setRevision((current) => current + 1)
    } catch (reason) {
      setError(errorMessage(reason))
    } finally {
      setBusy(false)
    }
  }

  function details(entry: AccountHistoryEntry) {
    return (
      <div className="account-history__details">
        {entry.items.map((item, index) => (
          <p key={index}><span>{item.label} ×{toNumber(item.quantity)}</span><span>{formatCurrency(item.total)}</span></p>
        ))}
        {toNumber(entry.discount) > 0 && <p><span>Desconto</span><span>−{formatCurrency(entry.discount)}</span></p>}
        {entry.payments.map((payment, index) => (
          <p key={`p${index}`}><span>{METHOD_LABEL[payment.method] ?? payment.method}, {new Date(payment.paid_at).toLocaleString('pt-MZ', { dateStyle: 'short', timeStyle: 'short' })}</span><span>{formatCurrency(payment.amount)}</span></p>
        ))}
        <small>{[entry.receipt_number, entry.phone, entry.responsible, entry.notes].filter(Boolean).join(' · ')}</small>
        {entry.state === 'open' && entry.department === department && (
          <button type="button" className="primary-button" onClick={() => onOpen(entry.id)}>Abrir conta</button>
        )}
        {entry.state === 'debt' && (
          <div className="account-history__receive">
            <select className="touch-input" aria-label="Método de pagamento" value={method} onChange={(event) => setMethod(event.target.value)}>
              {Object.values(METHOD_LABEL).map((label) => <option key={label}>{label}</option>)}
            </select>
            <button type="button" className="primary-button" disabled={busy} onClick={() => void receive(entry)}>
              {busy ? 'A registar...' : `Receber ${formatCurrency(entry.balance_due)}`}
            </button>
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal-panel modal-panel--wide account-history" role="dialog" aria-label="Histórico de contas" onClick={(event) => event.stopPropagation()}>
        <div className="modal-header">
          <h3 className="section-title" style={{ margin: 0 }}>Contas do {DEPT_LABEL[department]}</h3>
          <button type="button" className="modal-close" aria-label="Fechar" onClick={onClose}>✕</button>
        </div>

        <div className="account-history__filters">
          <div className="chip-group">
            {PERIODS.map(([value, label]) => {
              const range = periodDates(value)
              return <button key={value} type="button" className={`chip-button${range[0] === from && range[1] === to ? ' is-selected' : ''}`} onClick={() => setRange(range)}>{label}</button>
            })}
          </div>
          <div className="account-history__dates">
            <input className="touch-input" type="date" aria-label="De" value={from} max={to} onChange={(event) => { const value = event.target.value; if (value) setRange([value, value > to ? value : to]) }} />
            <span>a</span>
            <input className="touch-input" type="date" aria-label="Até" value={to} min={from} onChange={(event) => { const value = event.target.value; if (value) setRange([value < from ? value : from, value]) }} />
          </div>
          <input className="touch-input" type="search" value={query} placeholder="Cliente, telefone, mesa, produto ou recibo" onChange={(event) => setQuery(event.target.value)} />
          <div className="chip-group">
            {FILTERS.map(([value, label]) => (
              <button key={value} type="button" className={`chip-button${filter === value ? ' is-selected' : ''}`} onClick={() => setFilter(value)}>
                {label} {value === 'all' ? matching.length : ofState(value).length}
              </button>
            ))}
          </div>
        </div>

        <div className="account-history__totals">
          <span>Recebido <strong>{formatCurrency(sum(received, (entry) => entry.total) - sum(received, (entry) => entry.balance_due))}</strong></span>
          <span>Em dívida <strong>{formatCurrency(sum(received, (entry) => entry.balance_due))}</strong></span>
          <span>Por fechar <strong>{formatCurrency(sum(ofState('open'), (entry) => entry.total))}</strong></span>
        </div>

        {error && <p className="danger-text" role="alert">{error}</p>}
        <div className="account-history__list" aria-busy={data?.key !== key}>
          {ordered.map(([group, entries]) => (
            <section key={group}>
              <h4>{group}</h4>
              {entries.map((entry) => (
                <div key={entry.id} className="account-history__entry">
                  <button type="button" aria-expanded={openId === entry.id} onClick={() => setOpenId(openId === entry.id ? '' : entry.id)}>
                    <span className="account-history__time">{entry.state === 'open' ? new Date(entry.at).toLocaleDateString('pt-MZ', { day: '2-digit', month: '2-digit' }) : time(entry.at)}</span>
                    <span className="account-history__who">
                      <strong>{entry.customer && !entry.label.includes(entry.customer) ? `${entry.label} — ${entry.customer}` : entry.label || entry.customer}</strong>
                      <small>{entry.items.map((item) => (toNumber(item.quantity) > 1 ? `${item.label} ×${toNumber(item.quantity)}` : item.label)).join(', ')}</small>
                      {entry.department !== department && <small>Paga no {DEPT_LABEL[entry.department]}</small>}
                    </span>
                    <span className="account-history__value">
                      <strong>{formatCurrency(entry.total)}</strong>
                      <small className={`is-${entry.state}`}>{STATE_LABEL[entry.state]}</small>
                    </span>
                  </button>
                  {openId === entry.id && details(entry)}
                </div>
              ))}
            </section>
          ))}
          {data?.key === key && visible.length === 0 && <p className="empty-state">Não há contas com estes filtros. Escolha outro período ou estado.</p>}
          {data?.truncated && <p className="touch-helper">O período tem mais de 500 contas. Encurte as datas para ver todas.</p>}
        </div>
      </div>
    </div>
  )
}
