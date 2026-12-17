import type { PromotionStatus } from '../../types/models'
import './loyalty-card.css'

function describe({ paid, threshold, free_used, free_limit }: PromotionStatus): string {
  const missing = threshold - paid
  if (missing > 0) return missing === 1 ? 'Falta 1 pago para os free' : `Faltam ${missing} pagos para os free`
  if (!free_limit) return 'Free até ao fim do mês'
  const left = free_limit - free_used
  return left > 0 ? `${left} free por usar este mês` : 'Free deste mês já usados'
}

/** O cartão do cliente: uma bola por corte pago, como no cartão de papel. */
export function LoyaltyCard({ status }: { status: PromotionStatus }) {
  const done = Math.min(status.paid, status.threshold)
  return (
    <div className={`loyalty-card${done >= status.threshold ? ' is-free' : ''}`}>
      <div>
        <strong>{status.name}</strong>
        <span>{describe(status)}</span>
      </div>
      {status.threshold <= 10 ? (
        <span className="loyalty-card__marks" role="img" aria-label={`${done} de ${status.threshold} pagos este mês`}>
          {Array.from({ length: status.threshold }, (_, index) => <i key={index} className={index < done ? 'is-done' : ''} />)}
        </span>
      ) : <b>{done}/{status.threshold}</b>}
    </div>
  )
}
