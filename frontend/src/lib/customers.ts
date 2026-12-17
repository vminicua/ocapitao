import type { Customer } from '../types/models'

/** Sem acentos nem maiúsculas, para comparar nomes. */
export function plainText(value: string): string {
  return value.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().trim()
}

/** Compara os últimos 9 dígitos: "+258 84 000 0000" e "840000000" são o mesmo número. */
export function samePhone(a: string | undefined, b: string | undefined): boolean {
  const [left, right] = [a ?? '', b ?? ''].map((value) => value.replace(/\D/g, '').slice(-9))
  return left.length >= 8 && left === right
}

export function searchCustomers(customers: Customer[], query: string, limit = 8): Customer[] {
  const text = plainText(query)
  const digits = query.replace(/\D/g, '')
  if (!text) return []
  return customers.filter((customer) =>
    customer.active !== false
    && (plainText(customer.full_name).includes(text) || (digits.length >= 3 && customer.phone.replace(/\D/g, '').includes(digits))),
  ).slice(0, limit)
}
