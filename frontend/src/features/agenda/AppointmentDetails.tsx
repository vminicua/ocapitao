import { useState } from 'react'

import { errorMessage, formatCurrency, toDateInput } from '../../lib/formatters'
import type { Appointment } from '../../types/models'
import { STATUS_LABEL, dayLabel, isDropped, timeLabel, whatsappLink } from './agenda'

interface Props {
  item: Appointment
  businessName: string
  canManage: boolean
  onSave: (payload: Record<string, unknown>, id: string) => Promise<unknown>
  onStart: (id: string) => Promise<unknown>
  onCancelSeries: (id: string, reason: string) => Promise<unknown>
  onEdit: () => void
  onClose: () => void
}

export function AppointmentDetails({ item, businessName, canManage, onSave, onStart, onCancelSeries, onEdit, onClose }: Props) {
  const [cancelling, setCancelling] = useState(false)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const waiting = ['scheduled', 'confirmed'].includes(item.status)
  const started = new Date(item.scheduled_for) <= new Date()
  const whatsapp = waiting ? whatsappLink(item, businessName) : null

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError('')
    try {
      await action()
      onClose()
    } catch (problem) {
      setError(errorMessage(problem))
    } finally {
      setBusy(false)
    }
  }
  const setStatus = (status: string, extra: Record<string, unknown> = {}) => run(() => onSave({ status, ...extra }, item.id))

  return (
    <div className="modal-overlay" onClick={(event) => event.target === event.currentTarget && onClose()}>
      <div className="modal-panel" role="dialog" aria-label={`Marcação de ${item.customer_name}`}>
        <div className="modal-header">
          <div>
            <p className="eyebrow">{dayLabel(toDateInput(new Date(item.scheduled_for)))}</p>
            <h3 className="section-title">{item.customer_name}</h3>
          </div>
          <button type="button" className="modal-close" onClick={onClose} aria-label="Fechar">✕</button>
        </div>
        <dl className="agenda-details">
          <div><dt>Estado</dt><dd><span className={`agenda-status is-${item.status}`}>{STATUS_LABEL[item.status]}</span></dd></div>
          <div><dt>Hora</dt><dd>{timeLabel(item.scheduled_for)} às {timeLabel(item.ends_at)}</dd></div>
          <div><dt>Serviço</dt><dd>{item.service_name}</dd></div>
          <div><dt>Quem atende</dt><dd>{item.employee_name}</dd></div>
          <div><dt>Preço</dt><dd>{formatCurrency(item.price)}{item.status === 'completed' && (item.payment_status === 'paid' ? ' (pago)' : ' (por pagar)')}</dd></div>
          {item.customer_phone && <div><dt>Telefone</dt><dd><a href={`tel:${item.customer_phone}`}>{item.customer_phone}</a></dd></div>}
          {item.notes && <div><dt>Notas</dt><dd>{item.notes}</dd></div>}
          {item.cancel_reason && isDropped(item) && <div><dt>Motivo</dt><dd>{item.cancel_reason}</dd></div>}
        </dl>

        {error && <p className="danger-text" role="alert">{error}</p>}

        {canManage && cancelling ? (
          <>
            <label className="touch-field"><span className="touch-label">Motivo (opcional)</span>
              <input className="touch-input" value={reason} maxLength={200} autoFocus onChange={(e) => setReason(e.target.value)} />
            </label>
            <div className="form-actions">
              <button type="button" className="ghost-button" disabled={busy} onClick={() => setCancelling(false)}>Voltar</button>
              <button type="button" className="ghost-button agenda-danger" disabled={busy} onClick={() => void setStatus('cancelled', { cancel_reason: reason.trim() })}>Cancelar marcação</button>
              {item.series_id && waiting && (
                <button type="button" className="ghost-button agenda-danger" disabled={busy} onClick={() => void run(() => onCancelSeries(item.id, reason.trim()))}>Cancelar esta e as seguintes</button>
              )}
            </div>
          </>
        ) : canManage && (
          <div className="form-actions">
            {waiting && <button type="button" className="primary-button" disabled={busy} onClick={() => void run(() => onStart(item.id))}>Iniciar atendimento</button>}
            {item.status === 'scheduled' && <button type="button" className="ghost-button" disabled={busy} onClick={() => void setStatus('confirmed')}>Confirmar</button>}
            {whatsapp && <a className="ghost-button" href={whatsapp} target="_blank" rel="noreferrer">Lembrar por WhatsApp</a>}
            {waiting && <button type="button" className="ghost-button" disabled={busy} onClick={onEdit}>Editar</button>}
            {waiting && started && <button type="button" className="ghost-button" disabled={busy} onClick={() => void setStatus('no_show')}>Faltou</button>}
            {item.status === 'in_progress' && <button type="button" className="ghost-button" disabled={busy} onClick={() => void setStatus('scheduled')}>Voltar a agendada</button>}
            {item.status === 'in_progress' && <button type="button" className="ghost-button" disabled={busy} onClick={() => void setStatus('completed')}>Dar como concluída</button>}
            {(waiting || item.status === 'in_progress') && <button type="button" className="ghost-button agenda-danger" disabled={busy} onClick={() => setCancelling(true)}>Cancelar</button>}
            {isDropped(item) && <button type="button" className="ghost-button" disabled={busy} onClick={() => void setStatus('scheduled')}>Repor marcação</button>}
          </div>
        )}
        {item.status === 'in_progress' && <p className="touch-helper">A marcação fica concluída quando a conta for paga.</p>}
      </div>
    </div>
  )
}
