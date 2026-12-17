import { useState } from 'react'

import { errorMessage, formatCurrency } from '../../lib/formatters'
import { samePhone } from '../../lib/customers'
import type { DeptKind, OpenAccount, Session } from '../../lib/useSessionManager'
import type { Customer } from '../../types/models'
import { ClientAutocomplete } from './ClientAutocomplete'
import './client-field.css'

const DEPT_LABEL: Record<DeptKind, string> = { bar: 'Bar', barbershop: 'Barbershop', carwash: 'Carwash' }

interface Props {
  session: Session
  customers: Customer[]
  /** Contas abertas noutros departamentos que parecem ser do mesmo cliente. */
  related: OpenAccount[]
  onChange: (meta: Partial<Pick<Session, 'clientName' | 'customerId' | 'phone'>>) => void
  /** Ausente quando o perfil não pode gravar clientes. */
  onCreate?: (name: string, phone: string) => Promise<Customer>
  onMerge: (accountId: string) => Promise<void>
}

/** Cliente da conta: procura por nome ou contacto e grava quem ainda não existe. */
export function ClientField({ session, customers, related, onChange, onCreate, onMerge }: Props) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const customer = customers.find((item) => item.id === session.customerId)
  const name = session.clientName?.trim() ?? ''
  const phone = session.phone?.trim() ?? ''
  const owner = session.customerId ? undefined : customers.find((item) => samePhone(item.phone, phone))
  const validPhone = phone.replace(/\D/g, '').length >= 8

  function link(found: Customer) {
    setError('')
    onChange({ clientName: found.full_name, customerId: found.id, phone: found.phone })
  }

  async function register() {
    if (session.customerId || busy || !onCreate || !name || !validPhone || owner) return
    setBusy(true)
    setError('')
    try {
      link(await onCreate(name, phone))
    } catch (reason) {
      setError(errorMessage(reason))
    } finally {
      setBusy(false)
    }
  }

  async function merge(account: OpenAccount) {
    setBusy(true)
    setError('')
    try {
      await onMerge(account.id)
    } catch (reason) {
      setError(errorMessage(reason))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="client-field">
      <ClientAutocomplete
        value={session.clientName ?? ''}
        customers={customers}
        placeholder="Cliente: nome ou telefone"
        onChange={(value, found) => {
          if (found) link(found)
          // Outro nome é outra pessoa: o contacto do cliente anterior não pode ficar.
          else onChange({ clientName: value, customerId: undefined, ...(session.customerId ? { phone: '' } : {}) })
        }}
      />
      {session.customerId ? (
        <p className="client-field__saved">Cliente gravado{customer?.phone ? ` · ${customer.phone}` : ''}</p>
      ) : name && (
        <>
          <input
            type="tel" className="touch-input" placeholder="Telefone, para gravar o cliente" aria-label="Telefone do cliente"
            value={session.phone ?? ''} disabled={busy}
            onChange={(event) => onChange({ phone: event.target.value })}
            onBlur={() => void register()}
            onKeyDown={(event) => { if (event.key === 'Enter') void register() }}
          />
          {owner && (
            <button type="button" className="client-field__action" onClick={() => link(owner)}>
              Este número é de {owner.full_name}. <strong>Usar</strong>
            </button>
          )}
          {onCreate && validPhone && !owner && (
            <button type="button" className="client-field__action" disabled={busy} onClick={() => void register()}>
              {busy ? 'A gravar...' : <>Cliente novo. <strong>Gravar</strong></>}
            </button>
          )}
        </>
      )}
      {related.map((account) => (
        <button key={account.id} type="button" className="client-field__account" disabled={busy} onClick={() => void merge(account)}>
          <span>Também tem conta no {DEPT_LABEL[account.dept]}<small>{account.label} · {formatCurrency(account.total)}</small></span>
          <strong>Juntar aqui</strong>
        </button>
      ))}
      {error && <p className="danger-text" role="alert">{error}</p>}
    </div>
  )
}
