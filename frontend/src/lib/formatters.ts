export function toNumber(value: number | string | undefined | null): number {
  if (typeof value === 'number') {
    return value
  }

  if (!value) {
    return 0
  }

  const parsed = Number.parseFloat(String(value).replace(',', '.'))
  return Number.isFinite(parsed) ? parsed : 0
}

export function formatCurrency(value: number | string | undefined | null): string {
  return `${toNumber(value).toLocaleString('pt-PT', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} MT`
}

export function formatDateTime(value?: string | null): string {
  if (!value) {
    return 'Sem registo'
  }

  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) {
    return value
  }

  return parsed.toLocaleString('pt-PT', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

/** Dia no fuso do computador (AAAA-MM-DD); toISOString devolveria o dia em UTC. */
export function toDateInput(value: Date | number = new Date()): string {
  const date = new Date(value)
  const pad = (part: number) => String(part).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

export function errorMessage(error: unknown, fallback = 'Não foi possível concluir a operação.'): string {
  return error instanceof Error && error.message ? error.message : fallback
}

/** Nome da conta com o cliente, sem o repetir quando a conta já o traz no nome. */
export function accountLabel(label: string, clientName?: string | null): string {
  return clientName && !label.includes(clientName) ? `${label} — ${clientName}` : label
}
