import { useCallback, useEffect, useState } from 'react'

import { createScheduleBlock, deleteScheduleBlock, getScheduleBlocks } from '../../lib/api'
import { errorMessage, toDateInput } from '../../lib/formatters'
import type { EmployeeRecord, ScheduleBlock } from '../../types/models'
import { dayDate, dayLabel, employeeName, shiftDay, timeLabel } from './agenda'

interface Props {
  accessToken: string
  day: string
  employees: EmployeeRecord[]
  onChanged: () => void
  onClose: () => void
}

function describe(block: ScheduleBlock): string {
  const start = toDateInput(new Date(block.starts_at))
  const end = toDateInput(new Date(block.ends_at))
  const allDay = timeLabel(block.starts_at) === '00:00' && timeLabel(block.ends_at) === '00:00'
  const lastDay = allDay ? shiftDay(end, -1) : end
  const hours = allDay ? 'dia inteiro' : `${timeLabel(block.starts_at)} às ${timeLabel(block.ends_at)}`
  if (block.repeats_weekly) {
    const until = block.repeat_until ? `, até ${dayLabel(block.repeat_until, { day: '2-digit', month: '2-digit', year: 'numeric' })}` : ''
    return `Todas as semanas, ${dayLabel(start, { weekday: 'long' }).toLowerCase()}, ${hours}${until}`
  }
  const days = start === lastDay ? dayLabel(start) : `${dayLabel(start)} a ${dayLabel(lastDay).toLowerCase()}`
  return `${days}, ${hours}`
}

export function BlocksModal({ accessToken, day, employees, onChanged, onClose }: Props) {
  const [blocks, setBlocks] = useState<ScheduleBlock[] | null>(null)
  const [employeeId, setEmployeeId] = useState('')
  const [from, setFrom] = useState(day)
  const [to, setTo] = useState(day)
  const [allDay, setAllDay] = useState(true)
  const [startTime, setStartTime] = useState('12:00')
  const [endTime, setEndTime] = useState('13:00')
  const [weekly, setWeekly] = useState(false)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(() => getScheduleBlocks(accessToken)
    .then((items) => setBlocks(items.filter((item) =>
      item.repeats_weekly ? !item.repeat_until || item.repeat_until >= toDateInput() : new Date(item.ends_at) > new Date())))
    .catch((reason: unknown) => setError(errorMessage(reason))), [accessToken])
  useEffect(() => { void load() }, [load])

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError('')
    try {
      await action()
      await load()
      onChanged()
      return true
    } catch (reason) {
      setError(errorMessage(reason))
      return false
    } finally {
      setBusy(false)
    }
  }

  async function add() {
    if (!from || !to || to < from) return setError('A data final não pode ser anterior à inicial.')
    const startsAt = allDay ? dayDate(from) : new Date(`${from}T${startTime}`)
    const endsAt = allDay ? dayDate(shiftDay(to, 1)) : new Date(`${to}T${endTime}`)
    const saved = await run(() => createScheduleBlock(accessToken, {
      employee_id: employeeId || null, starts_at: startsAt.toISOString(), ends_at: endsAt.toISOString(),
      repeats_weekly: weekly, reason: reason.trim(),
    }))
    if (saved) setReason('')
  }

  return (
    <div className="modal-overlay" onClick={(event) => event.target === event.currentTarget && onClose()}>
      <div className="modal-panel modal-panel--wide" role="dialog" aria-label="Folgas e pausas">
        <div className="modal-header">
          <div><p className="eyebrow">Agenda</p><h3 className="section-title">Folgas e pausas</h3></div>
          <button type="button" className="modal-close" onClick={onClose} aria-label="Fechar">✕</button>
        </div>
        <div className="form-grid">
          <label className="touch-field"><span className="touch-label">Quem</span>
            <select className="touch-input" value={employeeId} onChange={(e) => setEmployeeId(e.target.value)}>
              <option value="">Toda a casa (feriado, obras)</option>
              {employees.map((item) => <option key={item.id} value={item.id}>{employeeName(item)}</option>)}
            </select>
          </label>
          <label className="touch-field"><span className="touch-label">Motivo</span>
            <input className="touch-input" value={reason} maxLength={120} placeholder="Folga, almoço, feriado..." onChange={(e) => setReason(e.target.value)} />
          </label>
          <label className="touch-field"><span className="touch-label">De</span>
            <input className="touch-input" type="date" value={from} onChange={(e) => { setFrom(e.target.value); if (to < e.target.value) setTo(e.target.value) }} />
          </label>
          <label className="touch-field"><span className="touch-label">Até</span>
            <input className="touch-input" type="date" value={to} min={from} onChange={(e) => setTo(e.target.value)} />
          </label>
          {!allDay && <>
            <label className="touch-field"><span className="touch-label">Das</span><input className="touch-input" type="time" value={startTime} onChange={(e) => setStartTime(e.target.value)} /></label>
            <label className="touch-field"><span className="touch-label">Às</span><input className="touch-input" type="time" value={endTime} onChange={(e) => setEndTime(e.target.value)} /></label>
          </>}
          <label className="toggle-card"><input type="checkbox" checked={allDay} onChange={(e) => setAllDay(e.target.checked)} /><span>Dia inteiro</span></label>
          <label className="toggle-card"><input type="checkbox" checked={weekly} onChange={(e) => setWeekly(e.target.checked)} /><span>Repetir todas as semanas</span></label>
        </div>
        {error && <p className="danger-text" role="alert">{error}</p>}
        <button type="button" className="primary-button" disabled={busy} onClick={() => void add()}>{busy ? 'A guardar...' : 'Bloquear horário'}</button>
        <div className="record-list">
          {blocks?.map((block) => (
            <div className="record-row record-row--static" key={block.id}>
              <div className="record-main">
                <strong>{block.employee_name}{block.reason ? ` · ${block.reason}` : ''}</strong>
                <small>{describe(block)}</small>
              </div>
              <button type="button" className="ghost-button" disabled={busy} onClick={() => void run(() => deleteScheduleBlock(accessToken, block.id))}>Remover</button>
            </div>
          ))}
          {blocks?.length === 0 && <p className="empty-state">Sem folgas nem pausas registadas.</p>}
        </div>
      </div>
    </div>
  )
}
