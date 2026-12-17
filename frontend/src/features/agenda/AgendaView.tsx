import { useEffect, useMemo, useState } from 'react'

import { getAvailability } from '../../lib/api'
import { errorMessage, formatCurrency, toDateInput, toNumber } from '../../lib/formatters'
import type { AppSettings, Appointment, Availability, Customer, EmployeeRecord, Service } from '../../types/models'
import {
  DEPARTMENT_LABEL, STATUS_LABEL, dayLabel, employeeName, isDropped, isOpen, mondayOf, shiftDay, teamOf, timeLabel, type Department,
} from './agenda'
import { AppointmentDetails } from './AppointmentDetails'
import { AppointmentForm, type Draft } from './AppointmentForm'
import { BlocksModal } from './BlocksModal'
import { DayBoard } from './DayBoard'
import './agenda.css'

interface Props {
  accessToken: string
  settings: AppSettings
  appointments: Appointment[]
  customers: Customer[]
  employees: EmployeeRecord[]
  services: Service[]
  canManage: boolean
  canManageCustomers: boolean
  onSave: (payload: Record<string, unknown>, id?: string) => Promise<Appointment>
  onStart: (id: string) => Promise<unknown>
  onCancelSeries: (id: string, reason: string) => Promise<unknown>
  onCreateCustomer: (payload: Record<string, unknown>) => Promise<Customer>
}

type View = 'day' | 'week' | 'list'
const VIEWS: Array<[View, string]> = [['day', 'Dia'], ['week', 'Semana'], ['list', 'Procurar']]
const LIST_LIMIT = 100

export function AgendaView(props: Props) {
  const { accessToken, settings, appointments, customers, employees, services, canManage, canManageCustomers, onSave, onStart, onCancelSeries, onCreateCustomer } = props
  const departments = (['barbershop', 'carwash'] as Department[]).filter((value) =>
    value === 'barbershop' ? settings.enable_barbershop_module : settings.enable_carwash_module)
  const [chosenDepartment, setDepartment] = useState<Department>('barbershop')
  const department = departments.includes(chosenDepartment) ? chosenDepartment : departments[0] ?? 'barbershop'
  const [view, setView] = useState<View>('day')
  const [day, setDay] = useState(() => toDateInput())
  const [query, setQuery] = useState('')
  const [chosenPerson, setPerson] = useState('')
  const [status, setStatus] = useState('all')
  const [selectedId, setSelectedId] = useState('')
  const [draft, setDraft] = useState<Draft | null>(null)
  const [showBlocks, setShowBlocks] = useState(false)
  const [availability, setAvailability] = useState<Availability | null>(null)
  const [revision, setRevision] = useState(0)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    getAvailability(accessToken, { date: day, department })
      .then((result) => { if (!cancelled) { setAvailability(result); setError('') } })
      .catch((reason: unknown) => { if (!cancelled) setError(errorMessage(reason)) })
    return () => { cancelled = true }
  }, [accessToken, day, department, revision])

  // Quem já não está na equipa continua no filtro enquanto tiver marcações.
  const people = employees.filter((employee) => teamOf(employees, department).includes(employee)
    || appointments.some((item) => item.department === department && item.employee_id === employee.id))
  const person = people.some((employee) => employee.id === chosenPerson) ? chosenPerson : ''

  const byDay = useMemo(() => {
    const result = new Map<string, Appointment[]>()
    for (const item of appointments) {
      if (item.department !== department || (person && item.employee_id !== person)) continue
      const key = toDateInput(new Date(item.scheduled_for))
      result.set(key, [...(result.get(key) ?? []), item])
    }
    for (const items of result.values()) items.sort((a, b) => a.scheduled_for.localeCompare(b.scheduled_for))
    return result
  }, [appointments, department, person])

  const today = byDay.get(day) ?? []
  const visible = today.filter((item) => !isDropped(item))
  const dropped = today.filter(isDropped)
  const team = teamOf(employees, department)
  const columns = employees.filter((employee) => (!person || employee.id === person)
    && (team.includes(employee) || employee.id === person || visible.some((item) => item.employee_id === employee.id)))
  const selected = appointments.find((item) => item.id === selectedId)
  const week = Array.from({ length: 7 }, (_, index) => shiftDay(mondayOf(day), index))

  const found = useMemo(() => {
    if (view !== 'list') return []
    const text = query.trim().toLowerCase()
    const digits = text.replace(/\D/g, '')
    return [...byDay.values()].flat().filter((item) =>
      (status === 'all' || item.status === status)
      && (!text || `${item.customer_name} ${item.service_name} ${item.employee_name}`.toLowerCase().includes(text)
        || (digits.length >= 3 && (item.customer_phone ?? '').includes(digits))),
    ).sort((a, b) => b.scheduled_for.localeCompare(a.scheduled_for))
  }, [byDay, query, status, view])

  function row(item: Appointment, withDay = false) {
    return (
      <button type="button" className="record-row" key={item.id} onClick={() => setSelectedId(item.id)}>
        <div className="record-main">
          <strong>{item.customer_name}</strong>
          <small>{withDay && `${dayLabel(toDateInput(new Date(item.scheduled_for)), { day: '2-digit', month: '2-digit', year: 'numeric' })}, `}{timeLabel(item.scheduled_for)} · {item.service_name} · {item.employee_name}</small>
        </div>
        <span className={`agenda-status is-${item.status}`}>{STATUS_LABEL[item.status]}</span>
      </button>
    )
  }

  const jump = view === 'week' ? 7 : 1
  const title = view === 'week'
    ? `${dayLabel(week[0], { day: 'numeric', month: 'short' })} a ${dayLabel(week[6], { day: 'numeric', month: 'short', year: 'numeric' })}`
    : dayLabel(day)

  return (
    <section className="module-layout">
      <div className="module-header">
        <div><p className="eyebrow">Agenda</p><h3 className="section-title">{view === 'list' ? 'Procurar marcações' : title}</h3></div>
        {canManage && (
          <div className="toolbar-actions agenda-actions">
            <button type="button" className="ghost-button" onClick={() => setShowBlocks(true)}>Folgas e pausas</button>
            {settings.allow_walk_in && <button type="button" className="ghost-button" onClick={() => setDraft({ department, day: toDateInput(), walkIn: true, employeeId: person || undefined })}>Chegou agora</button>}
            <button type="button" className="primary-button" onClick={() => setDraft({ department, day: day < toDateInput() ? toDateInput() : day, employeeId: person || undefined })}>+ Nova marcação</button>
          </div>
        )}
      </div>

      <div className="agenda-toolbar">
        <div className="chip-group">
          {VIEWS.map(([value, label]) => (
            <button key={value} type="button" className={`chip-button${view === value ? ' is-selected' : ''}`} onClick={() => setView(value)}>{label}</button>
          ))}
        </div>
        {view !== 'list' ? (
          <div className="chip-group">
            <button type="button" className="chip-button" aria-label="Anterior" onClick={() => setDay(shiftDay(day, -jump))}>‹</button>
            <button type="button" className={`chip-button${day === toDateInput() ? ' is-selected' : ''}`} onClick={() => setDay(toDateInput())}>Hoje</button>
            <button type="button" className="chip-button" aria-label="Seguinte" onClick={() => setDay(shiftDay(day, jump))}>›</button>
            <input className="touch-input agenda-date" type="date" aria-label="Escolher dia" value={day} onChange={(e) => e.target.value && setDay(e.target.value)} />
          </div>
        ) : (
          <div className="chip-group agenda-search">
            <input className="touch-input" type="search" value={query} placeholder="Cliente, telefone, serviço ou barbeiro" onChange={(e) => setQuery(e.target.value)} />
            <select className="touch-input" aria-label="Estado" value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="all">Todos os estados</option>
              {Object.entries(STATUS_LABEL).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </div>
        )}
        {people.length > 1 && (
          <select className="touch-input agenda-person" aria-label={department === 'barbershop' ? 'Barbeiro' : 'Técnico'} value={person} onChange={(e) => setPerson(e.target.value)}>
            <option value="">{department === 'barbershop' ? 'Todos os barbeiros' : 'Todos os técnicos'}</option>
            {people.map((employee) => <option key={employee.id} value={employee.id}>{employeeName(employee)}</option>)}
          </select>
        )}
        {departments.length > 1 && (
          <div className="chip-group">
            {departments.map((value) => <button key={value} type="button" className={`chip-button${department === value ? ' is-selected' : ''}`} onClick={() => setDepartment(value)}>{DEPARTMENT_LABEL[value]}</button>)}
          </div>
        )}
      </div>

      {error && <p className="danger-text" role="alert">{error}</p>}

      {view === 'day' && (
        <>
          <div className="agenda-summary">
            <span><strong>{visible.length}</strong> {visible.length === 1 ? 'marcação' : 'marcações'}</span>
            <span><strong>{visible.filter((item) => item.status === 'scheduled').length}</strong> por confirmar</span>
            <span><strong>{formatCurrency(visible.reduce((sum, item) => sum + toNumber(item.price), 0))}</strong> previstos</span>
            {availability?.date === day && availability.closed && <span className="agenda-closed">Casa fechada neste dia</span>}
          </div>
          {columns.length > 0 ? (
            <DayBoard
              day={day} employees={columns} appointments={visible} availability={availability?.date === day ? availability : null}
              step={Math.max(5, settings.appointment_slot_minutes)} canManage={canManage}
              onSelect={(item) => setSelectedId(item.id)}
              onPick={(employeeId, time) => setDraft({ department, day, employeeId, time })}
            />
          ) : <p className="empty-state">Ainda não há colaboradores ativos neste departamento. Adicione-os em Configurações, Utilizadores.</p>}
          {dropped.length > 0 && (
            <article className="panel">
              <div className="panel-head"><h4>Canceladas e faltas</h4><span className="chip">{dropped.length}</span></div>
              <div className="record-list">{dropped.map((item) => row(item))}</div>
            </article>
          )}
        </>
      )}

      {view === 'week' && (
        <div className="agenda-week">
          {week.map((date) => {
            const items = (byDay.get(date) ?? []).filter((item) => !isDropped(item))
            return (
              <article key={date} className={`agenda-week__day${date === toDateInput() ? ' is-today' : ''}`}>
                <button type="button" className="agenda-week__head" onClick={() => { setDay(date); setView('day') }}>
                  <strong>{dayLabel(date, { weekday: 'short', day: 'numeric' })}</strong>
                  <small>{items.length || 'Livre'}</small>
                </button>
                {items.map((item) => (
                  <button key={item.id} type="button" className={`agenda-week__item is-${item.status}`} onClick={() => setSelectedId(item.id)}>
                    <strong>{timeLabel(item.scheduled_for)} {item.customer_name}</strong>
                    <small>{item.employee_name}</small>
                  </button>
                ))}
              </article>
            )
          })}
        </div>
      )}

      {view === 'list' && (
        <article className="panel">
          <div className="panel-head"><h4>{found.length} {found.length === 1 ? 'marcação' : 'marcações'}</h4><span className="chip">{found.filter(isOpen).length} em aberto</span></div>
          <div className="record-list">
            {found.slice(0, LIST_LIMIT).map((item) => row(item, true))}
            {found.length === 0 && <p className="empty-state">Nenhuma marcação encontrada.</p>}
            {found.length > LIST_LIMIT && <p className="touch-helper">A mostrar as {LIST_LIMIT} mais recentes. Refine a pesquisa para ver outras.</p>}
          </div>
        </article>
      )}

      {selected && !draft && (
        <AppointmentDetails
          key={selected.id} item={selected} businessName={settings.business_name} canManage={canManage}
          onSave={onSave} onStart={onStart} onCancelSeries={onCancelSeries}
          onEdit={() => setDraft({ item: selected, department: selected.department, day: toDateInput(new Date(selected.scheduled_for)) })}
          onClose={() => setSelectedId('')}
        />
      )}
      {draft && (
        <AppointmentForm
          accessToken={accessToken} draft={draft} departments={departments} appointments={appointments} customers={customers}
          employees={employees} services={services} canCreateCustomer={canManageCustomers}
          onCreateCustomer={onCreateCustomer} onSave={onSave} onStart={onStart}
          onClose={() => { setDraft(null); setSelectedId('') }}
        />
      )}
      {showBlocks && (
        <BlocksModal
          accessToken={accessToken} day={day} employees={employees.filter((employee) => employee.is_active_employee)}
          onChanged={() => setRevision((current) => current + 1)} onClose={() => setShowBlocks(false)}
        />
      )}
    </section>
  )
}
