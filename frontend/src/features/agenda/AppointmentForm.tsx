import { useEffect, useMemo, useState } from 'react'

import { ClientAutocomplete } from '../../components/shared/ClientAutocomplete'
import { getAvailability } from '../../lib/api'
import { errorMessage, formatCurrency, toDateInput, toNumber } from '../../lib/formatters'
import type { Appointment, Availability, Customer, EmployeeRecord, Service } from '../../types/models'
import { DEPARTMENT_LABEL, durationLabel, employeeName, isOpen, teamOf, timeLabel, type Department } from './agenda'

export interface Draft {
  item?: Appointment
  department: Department
  day: string
  time?: string
  employeeId?: string
  walkIn?: boolean
}

interface Props {
  accessToken: string
  draft: Draft
  departments: Department[]
  appointments: Appointment[]
  customers: Customer[]
  employees: EmployeeRecord[]
  services: Service[]
  canCreateCustomer: boolean
  onCreateCustomer: (payload: Record<string, unknown>) => Promise<Customer>
  onSave: (payload: Record<string, unknown>, id?: string) => Promise<Appointment>
  onStart: (id: string) => Promise<unknown>
  onClose: () => void
}

function currentTime(): string {
  return timeLabel(new Date())
}

export function AppointmentForm(props: Props) {
  const { accessToken, draft, departments, appointments, customers, employees, services, canCreateCustomer, onCreateCustomer, onSave, onStart, onClose } = props
  const { item, walkIn = false } = draft
  const [department, setDepartment] = useState<Department>(item?.department ?? draft.department)
  const [customerName, setCustomerName] = useState(item?.customer_name ?? '')
  const [customerId, setCustomerId] = useState(item?.customer_id ?? '')
  const [phone, setPhone] = useState('')
  const [serviceIds, setServiceIds] = useState<string[]>(item?.service_id ? [item.service_id, ...(item.extra_service_ids ?? [])] : [])
  const [serviceSearch, setServiceSearch] = useState('')
  const [employeeId, setEmployeeId] = useState(item?.employee_id ?? draft.employeeId ?? '')
  const [day, setDay] = useState(item ? toDateInput(new Date(item.scheduled_for)) : draft.day)
  const [time, setTime] = useState(item ? timeLabel(item.scheduled_for) : draft.time ?? '')
  const [outsideHours, setOutsideHours] = useState(false)
  const [repeatWeeks, setRepeatWeeks] = useState(0)
  const [notes, setNotes] = useState(item?.notes ?? '')
  const [availability, setAvailability] = useState<Availability | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const chosen = serviceIds.map((id) => services.find((service) => service.id === id)).filter((service): service is Service => Boolean(service))
  const catalogDuration = chosen.reduce((sum, service) => sum + service.duration_minutes, 0)
  const sameServices = item && [item.service_id, ...(item.extra_service_ids ?? [])].join() === serviceIds.join()
  const duration = sameServices && item.duration_minutes ? item.duration_minutes : catalogDuration
  const price = sameServices ? toNumber(item.price) : chosen.reduce((sum, service) => sum + toNumber(service.price), 0)
  const team = teamOf(employees, department)
  // Um colaborador já escolhido continua visível, mesmo que tenha mudado de equipa.
  const choices = employees.filter((employee) => team.includes(employee) || employee.id === item?.employee_id
    || (employee.is_active_employee && employee.department === 'management'))

  const groups = useMemo(() => {
    const query = serviceSearch.trim().toLowerCase()
    const result = new Map<string, Service[]>()
    for (const service of services) {
      if (service.department !== department || (!service.active && !serviceIds.includes(service.id))) continue
      if (query && !`${service.name} ${service.category}`.toLowerCase().includes(query)) continue
      result.set(service.category, [...(result.get(service.category) ?? []), service])
    }
    return [...result]
  }, [department, serviceIds, serviceSearch, services])

  useEffect(() => {
    if (walkIn || !duration || !day) return
    let cancelled = false
    const params: Record<string, string> = { date: day, department, duration: String(duration) }
    if (employeeId) params.employee_id = employeeId
    if (item) params.exclude = item.id
    getAvailability(accessToken, params)
      .then((result) => { if (!cancelled) setAvailability(result) })
      .catch((reason: unknown) => { if (!cancelled) setError(errorMessage(reason)) })
    return () => { cancelled = true }
  }, [accessToken, day, department, duration, employeeId, item, walkIn])

  const slots = availability?.date === day ? availability.slots : []
  const slotAt = slots.find((slot) => timeLabel(slot.start) === time)

  function toggleService(id: string) {
    setServiceIds((current) => (current.includes(id) ? current.filter((value) => value !== id) : [...current, id]))
  }

  function chooseCustomer(name: string, customer?: Customer) {
    setCustomerName(name)
    setCustomerId(customer?.id ?? '')
    if (customer?.preferred_barber && !employeeId && team.some((member) => member.id === customer.preferred_barber)) {
      setEmployeeId(customer.preferred_barber)
    }
  }

  /** Com "qualquer colaborador", entrega a marcação a quem tem menos trabalho nesse dia. */
  function leastBusy(ids: string[]): string | undefined {
    const load = (id: string) => appointments.filter((entry) =>
      entry.employee_id === id && isOpen(entry) && toDateInput(new Date(entry.scheduled_for)) === day).length
    return [...ids].sort((a, b) => load(a) - load(b))[0]
  }

  async function submit(startNow = false) {
    setError('')
    const moment = walkIn ? currentTime() : time
    if (!customerName.trim()) return setError('Indique o cliente.')
    if (chosen.length === 0) return setError('Escolha pelo menos um serviço.')
    if (!moment) return setError('Escolha a hora.')
    const assigned = employeeId || (slotAt && leastBusy(slotAt.employee_ids))
    if (!assigned) return setError(walkIn ? 'Escolha quem vai atender.' : 'Ninguém está livre a essa hora. Escolha outra hora ou o colaborador.')
    setBusy(true)
    try {
      let customer = customerId
      if (!customer) {
        if (!canCreateCustomer) throw new Error('Escolha um cliente registado; o seu perfil não permite criar clientes.')
        if (phone.replace(/\D/g, '').length < 8) throw new Error('Para registar o cliente novo, indique o telefone.')
        customer = (await onCreateCustomer({ full_name: customerName.trim(), phone, active: true })).id
        // Se a marcação falhar a seguir, não se volta a criar o cliente.
        setCustomerId(customer)
      }
      const start = walkIn ? new Date() : new Date(`${day}T${moment}`)
      const unchanged = item && timeLabel(item.scheduled_for) === moment && toDateInput(new Date(item.scheduled_for)) === day
      const payload: Record<string, unknown> = {
        department,
        customer_id: customer,
        employee_id: assigned,
        notes: notes.trim(),
        outside_hours: outsideHours,
        ...(unchanged ? {} : { scheduled_for: start.toISOString() }),
        ...(sameServices ? {} : { service_id: serviceIds[0], extra_service_ids: serviceIds.slice(1) }),
        ...(item ? {} : { walk_in: walkIn, repeat_weeks: repeatWeeks }),
      }
      const saved = await onSave(payload, item?.id)
      onClose()
      if (startNow) await onStart(saved.id)
    } catch (reason) {
      setError(errorMessage(reason))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="modal-overlay">
      <div className="modal-panel modal-panel--wide" role="dialog" aria-label={item ? 'Editar marcação' : 'Nova marcação'}>
        <div className="modal-header">
          <div>
            <p className="eyebrow">{walkIn ? 'Sem marcação' : DEPARTMENT_LABEL[department]}</p>
            <h3 className="section-title">{item ? 'Editar marcação' : walkIn ? 'Cliente que chegou agora' : 'Nova marcação'}</h3>
          </div>
          <button type="button" className="modal-close" onClick={onClose} aria-label="Fechar">✕</button>
        </div>

        {!item && departments.length > 1 && (
          <div className="chip-group">
            {departments.map((value) => (
              <button key={value} type="button" className={`chip-button${department === value ? ' is-selected' : ''}`}
                onClick={() => { setDepartment(value); setServiceIds([]); setEmployeeId(''); setTime('') }}>{DEPARTMENT_LABEL[value]}</button>
            ))}
          </div>
        )}

        <div className="form-grid">
          <div className="touch-field"><span className="touch-label">Cliente</span>
            <ClientAutocomplete value={customerName} onChange={chooseCustomer} customers={customers.filter((customer) => customer.active !== false)} placeholder="Nome ou telefone" />
          </div>
          {customerName.trim() && !customerId ? (
            <label className="touch-field"><span className="touch-label">Telefone do cliente novo</span>
              <input className="touch-input" type="tel" value={phone} placeholder="84 000 0000" onChange={(e) => setPhone(e.target.value)} />
            </label>
          ) : (
            <label className="touch-field"><span className="touch-label">Quem atende</span>
              <select className="touch-input" value={employeeId} onChange={(e) => setEmployeeId(e.target.value)}>
                <option value="">{walkIn ? 'Selecione' : 'Quem estiver livre'}</option>
                {choices.map((employee) => <option key={employee.id} value={employee.id}>{employeeName(employee)}</option>)}
              </select>
            </label>
          )}
          {customerName.trim() && !customerId && (
            <label className="touch-field"><span className="touch-label">Quem atende</span>
              <select className="touch-input" value={employeeId} onChange={(e) => setEmployeeId(e.target.value)}>
                <option value="">{walkIn ? 'Selecione' : 'Quem estiver livre'}</option>
                {choices.map((employee) => <option key={employee.id} value={employee.id}>{employeeName(employee)}</option>)}
              </select>
            </label>
          )}
        </div>

        <div className="touch-field">
          <span className="touch-label">Serviços</span>
          <input className="touch-input" type="search" value={serviceSearch} placeholder="Procurar corte, barba, tranças..." onChange={(e) => setServiceSearch(e.target.value)} />
          <div className="agenda-services">
            {groups.map(([category, items]) => (
              <div key={category} className="agenda-services__group">
                <strong>{category}</strong>
                {items.map((service) => (
                  <label key={service.id} className={`agenda-service${serviceIds.includes(service.id) ? ' is-selected' : ''}`}>
                    <input type="checkbox" checked={serviceIds.includes(service.id)} onChange={() => toggleService(service.id)} />
                    <span>{service.name}<small>{durationLabel(service.duration_minutes)}</small></span>
                    <b>{formatCurrency(service.price)}</b>
                  </label>
                ))}
              </div>
            ))}
            {groups.length === 0 && <p className="empty-state">Nenhum serviço encontrado.</p>}
          </div>
        </div>

        {!walkIn && (
          <>
            <div className="form-grid">
              <label className="touch-field"><span className="touch-label">Dia</span>
                <input className="touch-input" type="date" value={day} onChange={(e) => setDay(e.target.value)} />
              </label>
              <label className="touch-field"><span className="touch-label">Hora</span>
                <input className="touch-input" type="time" value={time} onChange={(e) => setTime(e.target.value)} />
              </label>
            </div>
            <div className="touch-field">
              <span className="touch-label">Horas livres</span>
              {chosen.length === 0 ? <p className="touch-helper">Escolha o serviço para ver as horas livres.</p>
                : availability?.date === day && availability.closed ? <p className="touch-helper">A casa está fechada neste dia.</p>
                : slots.length === 0 ? <p className="touch-helper">Sem horas livres neste dia para {durationLabel(duration)} de serviço.</p>
                : <div className="agenda-slots">
                    {slots.map((slot) => {
                      const label = timeLabel(slot.start)
                      return <button key={slot.start} type="button" className={`chip-button${label === time ? ' is-selected' : ''}`} onClick={() => setTime(label)}>{label}</button>
                    })}
                  </div>}
            </div>
            <div className="form-grid">
              {!item && (
                <label className="touch-field"><span className="touch-label">Repetir</span>
                  <select className="touch-input" value={repeatWeeks} onChange={(e) => setRepeatWeeks(Number(e.target.value))}>
                    <option value={0}>Só esta vez</option>
                    {[3, 7, 11].map((weeks) => <option key={weeks} value={weeks}>Todas as semanas ({weeks + 1} marcações)</option>)}
                  </select>
                </label>
              )}
              <label className="toggle-card"><input type="checkbox" checked={outsideHours} onChange={(e) => setOutsideHours(e.target.checked)} /><span>Permitir fora do horário da casa</span></label>
            </div>
          </>
        )}

        <label className="touch-field"><span className="touch-label">Notas</span>
          <textarea className="touch-input" rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />
        </label>

        {error && <p className="danger-text" role="alert">{error}</p>}
        <div className="agenda-form-footer">
          <span>{chosen.length > 0 ? <><strong>{formatCurrency(price)}</strong> · {durationLabel(duration)}</> : 'Nenhum serviço escolhido'}</span>
          <div className="form-actions">
            <button type="button" className="ghost-button" onClick={onClose} disabled={busy}>Voltar</button>
            <button type="button" className="primary-button" disabled={busy} onClick={() => void submit(walkIn)}>
              {busy ? 'A guardar...' : walkIn ? 'Iniciar atendimento' : item ? 'Guardar alterações' : 'Marcar'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
