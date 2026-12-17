import { useEffect, useRef, useState, type MouseEvent } from 'react'

import type { Appointment, Availability, EmployeeRecord } from '../../types/models'
import { STATUS_LABEL, dayDate, employeeName, timeLabel } from './agenda'

const PIXELS_PER_MINUTE = 1.6

interface Props {
  day: string
  employees: EmployeeRecord[]
  appointments: Appointment[]
  availability: Availability | null
  step: number
  canManage: boolean
  onSelect: (item: Appointment) => void
  onPick: (employeeId: string, time: string) => void
}

/** Marcações que se cruzam (um atendimento que acabou cedo, por exemplo) dividem a largura da coluna. */
function layOut(items: Appointment[]): Array<{ item: Appointment; lane: number; lanes: number }> {
  const result: Array<{ item: Appointment; lane: number; lanes: number }> = []
  let group: typeof result = []
  let laneEnds: string[] = []
  const closeGroup = () => {
    group.forEach((entry) => { entry.lanes = laneEnds.length })
    result.push(...group)
    group = []
    laneEnds = []
  }
  for (const item of [...items].sort((a, b) => a.scheduled_for.localeCompare(b.scheduled_for))) {
    if (laneEnds.every((end) => new Date(end) <= new Date(item.scheduled_for))) closeGroup()
    const free = laneEnds.findIndex((end) => new Date(end) <= new Date(item.scheduled_for))
    const lane = free === -1 ? laneEnds.length : free
    laneEnds[lane] = item.ends_at
    group.push({ item, lane, lanes: 1 })
  }
  closeGroup()
  return result
}

/** Quadro do dia: uma coluna por colaborador, com marcações e bloqueios à escala do tempo. */
export function DayBoard({ day, employees, appointments, availability, step, canManage, onSelect, onPick }: Props) {
  const midnight = dayDate(day).getTime()
  const minutes = (value: string | number | Date) => (new Date(value).getTime() - midnight) / 60000
  const [now, setNow] = useState(() => Date.now())
  const scroller = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 60000)
    return () => window.clearInterval(timer)
  }, [])

  const opens = availability?.opens_at ? minutes(availability.opens_at) : 8 * 60
  const closes = availability?.closes_at ? minutes(availability.closes_at) : 20 * 60
  const first = Math.floor(Math.min(opens, ...appointments.map((item) => minutes(item.scheduled_for))) / 60) * 60
  const last = Math.ceil(Math.max(closes, ...appointments.map((item) => minutes(item.ends_at))) / 60) * 60
  const height = (last - first) * PIXELS_PER_MINUTE
  const hours = Array.from({ length: (last - first) / 60 + 1 }, (_, index) => first + index * 60)
  const top = (value: number) => (value - first) * PIXELS_PER_MINUTE
  const nowMinutes = minutes(now)
  const showNow = nowMinutes >= first && nowMinutes <= last

  useEffect(() => {
    // Abrir na hora atual, ou na primeira marcação quando é outro dia.
    const start = appointments.length > 0 ? Math.min(...appointments.map((item) => minutes(item.scheduled_for))) : opens
    scroller.current?.scrollTo({ top: Math.max(0, top(showNow ? nowMinutes : start) - 60) })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [day, first])

  function pick(event: MouseEvent<HTMLDivElement>, employeeId: string) {
    if (!canManage || event.target !== event.currentTarget) return
    const offset = event.clientY - event.currentTarget.getBoundingClientRect().top
    const minute = Math.floor((first + offset / PIXELS_PER_MINUTE) / step) * step
    const pad = (value: number) => String(value).padStart(2, '0')
    onPick(employeeId, `${pad(Math.floor(minute / 60) % 24)}:${pad(minute % 60)}`)
  }

  return (
    <div className="agenda-board" ref={scroller}>
      <div className="agenda-board__grid" style={{ gridTemplateColumns: `3.6rem repeat(${employees.length}, minmax(11rem, 1fr))` }}>
        <div className="agenda-board__corner" />
        {employees.map((employee) => (
          <div key={employee.id} className="agenda-board__head">
            <strong>{employeeName(employee)}</strong>
            <small>{appointments.filter((item) => item.employee_id === employee.id).length} marcações</small>
          </div>
        ))}
        <div className="agenda-board__hours" style={{ height }}>
          {hours.slice(0, -1).map((hour) => <span key={hour} style={{ top: top(hour) }}>{String((hour / 60) % 24).padStart(2, '0')}:00</span>)}
        </div>
        {employees.map((employee) => (
          <div
            key={employee.id}
            className={`agenda-board__column${canManage ? ' is-clickable' : ''}`}
            style={{ height, backgroundSize: `100% ${60 * PIXELS_PER_MINUTE}px` }}
            onClick={(event) => pick(event, employee.id)}
          >
            {availability?.blocks.filter((block) => !block.employee_id || block.employee_id === employee.id).map((block) => {
              const start = Math.max(first, minutes(block.starts_at))
              const end = Math.min(last, minutes(block.ends_at))
              return end > start && (
                <div key={block.id} className="agenda-block" style={{ top: top(start), height: (end - start) * PIXELS_PER_MINUTE }}>
                  {block.reason || 'Indisponível'}
                </div>
              )
            })}
            {layOut(appointments.filter((item) => item.employee_id === employee.id)).map(({ item, lane, lanes }) => (
              <button
                key={item.id}
                type="button"
                className={`agenda-event is-${item.status}`}
                style={{ left: `calc(${(lane / lanes) * 100}% + 0.25rem)`, width: `calc(${100 / lanes}% - 0.5rem)`, top: top(minutes(item.scheduled_for)), height: Math.max(26, (minutes(item.ends_at) - minutes(item.scheduled_for)) * PIXELS_PER_MINUTE - 2) }}
                onClick={() => onSelect(item)}
                title={`${item.customer_name} · ${item.service_name} · ${STATUS_LABEL[item.status]}`}
              >
                <strong>{timeLabel(item.scheduled_for)} {item.customer_name}</strong>
                <span>{item.service_name}</span>
              </button>
            ))}
            {showNow && <div className="agenda-now" style={{ top: top(nowMinutes) }} />}
          </div>
        ))}
      </div>
    </div>
  )
}
