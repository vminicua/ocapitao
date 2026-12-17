import { toDateInput } from '../../lib/formatters'
import type { Appointment, EmployeeRecord } from '../../types/models'

export type Department = 'barbershop' | 'carwash'

export const DEPARTMENT_LABEL: Record<Department, string> = { barbershop: 'Barbershop', carwash: 'Carwash' }

export const STATUS_LABEL: Record<string, string> = {
  scheduled: 'Por confirmar',
  confirmed: 'Confirmada',
  in_progress: 'Em atendimento',
  completed: 'Concluída',
  cancelled: 'Cancelada',
  no_show: 'Faltou',
}

export const isOpen = (item: Appointment) => ['scheduled', 'confirmed', 'in_progress'].includes(item.status)
export const isDropped = (item: Appointment) => ['cancelled', 'no_show'].includes(item.status)

export function dayDate(day: string): Date {
  return new Date(`${day}T00:00`)
}

export function shiftDay(day: string, amount: number): string {
  const date = dayDate(day)
  date.setDate(date.getDate() + amount)
  return toDateInput(date)
}

export function mondayOf(day: string): string {
  return shiftDay(day, -((dayDate(day).getDay() + 6) % 7))
}

export function timeLabel(value: string | Date): string {
  return new Date(value).toLocaleTimeString('pt-PT', { hour: '2-digit', minute: '2-digit' })
}

export function dayLabel(day: string, options: Intl.DateTimeFormatOptions = { weekday: 'long', day: 'numeric', month: 'long' }): string {
  const text = dayDate(day).toLocaleDateString('pt-PT', options)
  return text.charAt(0).toUpperCase() + text.slice(1)
}

export function durationLabel(minutes: number): string {
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  return [hours && `${hours} h`, (rest || !hours) && `${rest} min`].filter(Boolean).join(' ')
}

export function employeeName(employee: EmployeeRecord): string {
  return employee.user.display_name || [employee.user.first_name, employee.user.last_name].filter(Boolean).join(' ') || employee.user.email
}

/** Quem atende no departamento; sem equipa definida, aparece a gestão. */
export function teamOf(employees: EmployeeRecord[], department: Department): EmployeeRecord[] {
  // O caixa pode estar no departamento, mas não atende clientes.
  const active = employees.filter((item) => item.is_active_employee && item.user.role?.code !== 'cashier')
  const team = active.filter((item) => item.department === department)
  return team.length > 0 ? team : active.filter((item) => item.department === 'management')
}

/** Ligação para o WhatsApp com a mensagem pronta; quem envia é o operador. */
export function whatsappLink(item: Appointment, businessName: string): string | null {
  const digits = (item.customer_phone ?? '').replace(/\D/g, '')
  if (digits.length < 8) return null
  const phone = digits.length === 9 && digits.startsWith('8') ? `258${digits}` : digits
  const day = dayLabel(toDateInput(new Date(item.scheduled_for)), { weekday: 'long', day: 'numeric', month: 'long' }).toLowerCase()
  const text = `Olá, ${item.customer_name.split(' ')[0]}! Daqui é ${businessName}. Tem marcação para ${day}, às ${timeLabel(item.scheduled_for)}: ${item.service_name}, com ${item.employee_name}. Confirma que vem?`
  return `https://wa.me/${phone}?text=${encodeURIComponent(text)}`
}
