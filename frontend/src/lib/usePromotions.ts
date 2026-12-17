import { useEffect, useState } from 'react'

import type { PosCartItem, PromotionStatus } from '../types/models'
import { previewPromotions } from './api'

/** Situação do cliente nas promoções, recalculada pelo servidor a cada mudança na conta. */
export function usePromotions(accessToken: string, customerId: string | undefined, items: PosCartItem[]) {
  const [result, setResult] = useState<{ key: string; statuses: PromotionStatus[]; failed: boolean } | null>(null)
  const services = items.filter((item) => item.service_id).map((item) => ({ service_id: item.service_id, quantity: item.quantity }))
  const key = customerId ? JSON.stringify({ customer_id: customerId, items: services }) : ''

  useEffect(() => {
    if (!key) return
    let cancelled = false
    previewPromotions(accessToken, JSON.parse(key))
      .then((statuses) => { if (!cancelled) setResult({ key, statuses, failed: false }) })
      .catch(() => { if (!cancelled) setResult({ key, statuses: [], failed: true }) })
    return () => { cancelled = true }
  }, [accessToken, key])

  const current = key && result?.key === key ? result : null
  const statuses = current?.statuses ?? []
  return {
    statuses,
    loading: Boolean(key) && !current,
    failed: current?.failed ?? false,
    offer: statuses.reduce((sum, status) => sum + Number(status.discount), 0),
    offerName: statuses.find((status) => Number(status.discount) > 0)?.name ?? '',
  }
}
