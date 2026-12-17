import { useCallback, useEffect, useState } from 'react'
import Swal from 'sweetalert2'

import { showErrorAlert, showSuccessToast } from '../../lib/alerts'
import { deletePromotion, getLoyaltyPrograms, getPromotions, saveLoyaltyProgram, savePromotion } from '../../lib/api'
import { errorMessage, formatCurrency } from '../../lib/formatters'
import type { Promotion, Service } from '../../types/models'
import '../../components/shared/loyalty-card.css'

interface Props {
  accessToken: string
  services: Service[]
  canManage: boolean
}

const plural = (count: number, one: string, many: string) => `${count} ${count === 1 ? one : many}`

function PromotionEditor({ promotion, services, canManage, onSave, onDelete, onCancel }: {
  promotion: Promotion | null
  services: Service[]
  canManage: boolean
  onSave: (payload: Record<string, unknown>, id?: string) => Promise<void>
  onDelete: (promotion: Promotion) => void
  onCancel: () => void
}) {
  const [name, setName] = useState(promotion?.name ?? 'Cartão VIP')
  const [paid, setPaid] = useState(String(promotion?.threshold_count ?? 3))
  const [limited, setLimited] = useState(Boolean(promotion?.max_redemptions_per_period))
  const [limit, setLimit] = useState(String(promotion?.max_redemptions_per_period || 3))
  const [startsOn, setStartsOn] = useState(promotion?.starts_on ?? '')
  const [endsOn, setEndsOn] = useState(promotion?.ends_on ?? '')
  const [active, setActive] = useState(promotion?.active ?? true)
  const [serviceIds, setServiceIds] = useState<string[]>(promotion?.eligible_services.map((service) => service.id) ?? [])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const department = promotion?.department ?? 'barbershop'
  const groups = new Map<string, Service[]>()
  for (const service of services) {
    if (service.department !== department || (!service.active && !serviceIds.includes(service.id))) continue
    groups.set(service.category, [...(groups.get(service.category) ?? []), service])
  }
  const paidCount = Number(paid)
  const limitCount = limited ? Number(limit) : 0

  async function save() {
    if (!name.trim()) return setError('Indique o nome.')
    if (!Number.isInteger(paidCount) || paidCount < 1) return setError('Indique quantos cortes são pagos (1 ou mais).')
    if (limited && (!Number.isInteger(limitCount) || limitCount < 1)) return setError('Indique quantos cortes são free (1 ou mais).')
    if (serviceIds.length === 0) return setError('Escolha pelo menos um corte aplicável.')
    setBusy(true)
    setError('')
    try {
      await onSave({
        name: name.trim(),
        department,
        eligible_service_ids: serviceIds,
        threshold_count: paidCount,
        max_redemptions_per_period: limitCount,
        starts_on: startsOn || null,
        ends_on: endsOn || null,
        active,
        ...(promotion ? {} : { period: 'calendar_month', reward_type: 'free_eligible_services', reward_value: 0 }),
      }, promotion?.id)
    } catch (reason) {
      setError(errorMessage(reason))
    } finally {
      setBusy(false)
    }
  }

  return (
    <fieldset className="promotion-editor" disabled={!canManage || busy}>
      <div className="form-grid">
        <label className="touch-field"><span className="touch-label">Nome</span>
          <input className="touch-input" value={name} maxLength={150} onChange={(event) => setName(event.target.value)} />
        </label>
        <label className="touch-field"><span className="touch-label">Cortes pagos no mês</span>
          <input className="touch-input" type="number" min="1" value={paid} onChange={(event) => setPaid(event.target.value)} />
        </label>
        <label className="touch-field"><span className="touch-label">Depois disso, são free</span>
          <select className="touch-input" value={limited ? 'limit' : 'all'} onChange={(event) => setLimited(event.target.value === 'limit')}>
            <option value="all">Todos os restantes do mês</option>
            <option value="limit">Até um máximo</option>
          </select>
        </label>
        {limited && (
          <label className="touch-field"><span className="touch-label">Máximo de free por mês</span>
            <input className="touch-input" type="number" min="1" value={limit} onChange={(event) => setLimit(event.target.value)} />
          </label>
        )}
        <label className="touch-field"><span className="touch-label">Válido de (opcional)</span>
          <input className="touch-input" type="date" value={startsOn} onChange={(event) => setStartsOn(event.target.value)} />
        </label>
        <label className="touch-field"><span className="touch-label">Até (opcional)</span>
          <input className="touch-input" type="date" value={endsOn} onChange={(event) => setEndsOn(event.target.value)} />
        </label>
        <label className="toggle-card"><input type="checkbox" checked={active} onChange={(event) => setActive(event.target.checked)} /><span>Ativo</span></label>
      </div>

      <div className="touch-field">
        <span className="touch-label">Cortes aplicáveis ({serviceIds.length})</span>
        <div className="promotion-services">
          {[...groups].map(([category, items]) => [
            <strong key={category}>{category}</strong>,
            ...items.map((service) => (
              <label key={service.id}>
                <input
                  type="checkbox"
                  checked={serviceIds.includes(service.id)}
                  onChange={() => setServiceIds((current) => current.includes(service.id) ? current.filter((id) => id !== service.id) : [...current, service.id])}
                />
                <span>{service.name}</span>
                <small>{formatCurrency(service.price)}</small>
              </label>
            )),
          ])}
        </div>
      </div>

      {error && <p className="danger-text" role="alert">{error}</p>}
      {canManage && (
        <div className="form-actions">
          <button type="button" className="primary-button" onClick={() => void save()}>{busy ? 'A guardar...' : 'Guardar'}</button>
          {promotion
            ? <button type="button" className="ghost-button" onClick={() => onDelete(promotion)}>Apagar</button>
            : <button type="button" className="ghost-button" onClick={onCancel}>Cancelar</button>}
        </div>
      )}
    </fieldset>
  )
}

export function LoyaltySettings({ accessToken, services, canManage }: Props) {
  const [programs, setPrograms] = useState<Record<string, unknown>[]>([])
  const [promotions, setPromotions] = useState<Promotion[] | null>(null)
  const [creating, setCreating] = useState(false)

  const load = useCallback(async () => {
    const [nextPrograms, nextPromotions] = await Promise.all([getLoyaltyPrograms(accessToken), getPromotions(accessToken)])
    setPrograms(nextPrograms)
    setPromotions(nextPromotions)
  }, [accessToken])

  useEffect(() => {
    void load().catch((error: unknown) => showErrorAlert('Falha ao carregar fidelização', errorMessage(error)))
  }, [load])

  async function handleSave(payload: Record<string, unknown>, id?: string) {
    await savePromotion(accessToken, payload, id)
    await load()
    setCreating(false)
    void showSuccessToast('Cartão guardado.')
  }

  async function handleDelete(promotion: Promotion) {
    const answer = await Swal.fire({
      icon: 'warning',
      title: `Apagar "${promotion.name}"?`,
      text: 'Os clientes deixam de ter cortes free por este cartão. As vendas já feitas não mudam.',
      showCancelButton: true,
      confirmButtonText: 'Apagar',
      cancelButtonText: 'Voltar',
      confirmButtonColor: '#c3293a',
    })
    if (!answer.isConfirmed) return
    try {
      await deletePromotion(accessToken, promotion.id)
      await load()
    } catch (error) {
      void showErrorAlert('Não foi possível apagar', errorMessage(error))
    }
  }

  async function ensureProgram() {
    try {
      await saveLoyaltyProgram(accessToken, {
        name: 'Fidelização O Capitão',
        points_per_currency: '0.0100',
        currency_value_per_point: '1.0000',
        points_expire_days: 365,
        active: true,
      }, programs[0]?.id as string | undefined)
      await load()
      void showSuccessToast('Programa de pontos guardado.')
    } catch (error) {
      void showErrorAlert('Não foi possível guardar', errorMessage(error))
    }
  }

  return (
    <div className="stack">
      <article className="panel">
        <div className="panel-head">
          <h4>Cartão de cortes</h4>
          {canManage && !creating && <button type="button" className="ghost-button" onClick={() => setCreating(true)}>+ Novo cartão</button>}
        </div>
        <p className="touch-helper">
          {promotions?.filter((item) => item.active).map((item) =>
            `${item.name}: ${plural(item.threshold_count, 'corte pago', 'cortes pagos')} no mês, depois ${item.max_redemptions_per_period ? `até ${item.max_redemptions_per_period} free` : 'os restantes do mês são free'}.`).join(' ')}
          {' '}A conta recomeça no dia 1 de cada mês. Só contam cortes já pagos, com o cliente escolhido na venda.
        </p>
        {creating && <PromotionEditor promotion={null} services={services} canManage={canManage} onSave={handleSave} onDelete={() => undefined} onCancel={() => setCreating(false)} />}
        {promotions?.map((promotion) => (
          <PromotionEditor key={promotion.id} promotion={promotion} services={services} canManage={canManage} onSave={handleSave} onDelete={(item) => void handleDelete(item)} onCancel={() => undefined} />
        ))}
        {promotions?.length === 0 && !creating && <p className="empty-state">Ainda não há nenhum cartão.</p>}
      </article>

      <article className="panel">
        <div className="panel-head">
          <h4>Programa de pontos</h4>
          <span className="chip">{programs.length ? 'Ativo' : 'Por configurar'}</span>
        </div>
        <p className="touch-helper">Acumula pontos em vendas totalmente pagas e retira-os se a venda for cancelada.</p>
        {canManage && <button type="button" className="primary-button" onClick={() => void ensureProgram()}>Configurar 1 ponto por 100 MT</button>}
      </article>
    </div>
  )
}
