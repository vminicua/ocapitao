import { useState } from 'react'

import { CalculatorModal } from '../../components/modals/CalculatorModal'
import { PaymentModal } from '../../components/modals/PaymentModal'
import { ClientField } from '../../components/shared/ClientField'
import { AccountHistory } from '../../components/shared/AccountHistory'
import { SplitMergeModal } from '../../components/modals/SplitMergeModal'
import { accountLabel, formatCurrency, toNumber } from '../../lib/formatters'
import { useSessionManager } from '../../lib/useSessionManager'
import { usePromotions } from '../../lib/usePromotions'
import { LoyaltyCard } from '../../components/shared/LoyaltyCard'
import type { Customer, EmployeeRecord, PosCartItem, Product, SaleRecord, Transaction } from '../../types/models'

interface BarViewProps {
  accessToken: string
  products: Product[]
  customers: Customer[]
  employees: EmployeeRecord[]
  onTransactionComplete: (transaction: Transaction) => Promise<SaleRecord>
  canApplyDiscount: boolean
  onCreateCustomer?: (name: string, phone: string) => Promise<Customer>
  onMarkAsPaid: (saleId: string, method: string) => Promise<void>
}

const CARD_TONES = [
  'tone-lime', 'tone-mint', 'tone-aqua', 'tone-sand',
  'tone-peach', 'tone-lilac', 'tone-sky', 'tone-rose', 'tone-gold',
]
function catTone(cat: string): string {
  let h = 0
  for (const c of cat) h = ((h << 5) - h + c.charCodeAt(0)) | 0
  return CARD_TONES[Math.abs(h) % CARD_TONES.length]
}
function groupBy<T>(arr: T[], key: (item: T) => string): Record<string, T[]> {
  return arr.reduce<Record<string, T[]>>((acc, item) => {
    ;(acc[key(item)] ??= []).push(item)
    return acc
  }, {})
}

export function BarView({ accessToken, products, customers, employees, onTransactionComplete, canApplyDiscount, onCreateCustomer, onMarkAsPaid }: BarViewProps) {
  const sm = useSessionManager('bar', accessToken)
  const promotions = usePromotions(accessToken, sm.active.customerId, sm.active.items)
  const [search, setSearch] = useState('')
  const [showCalc, setShowCalc] = useState(false)
  const [showHistory, setShowHistory] = useState(false)
  const [showPayment, setShowPayment] = useState(false)
  const [splitMode, setSplitMode] = useState<'split' | 'merge' | null>(null)
  const [editingLabel, setEditingLabel] = useState<string | null>(null)
  const [labelDraft, setLabelDraft] = useState('')

  const activeProducts = products.filter((product) => product.department === 'bar' && product.active && product.item_type === 'resale')
  const grouped = groupBy(activeProducts, (product) => product.category_name || product.category_path || product.category || 'Produtos')
  const categories = Object.entries(grouped).map(([label, items]) => ({ key: label, label, count: items.length }))
  const [selectedCategory, setSelectedCategory] = useState('')
  const currentCategory = categories.some((category) => category.key === selectedCategory)
    ? selectedCategory
    : categories[0]?.key ?? ''
  const visibleProducts = (search ? activeProducts : grouped[currentCategory] ?? []).filter((product) =>
    !search || product.name.toLowerCase().includes(search.toLowerCase()),
  )

  const subtotal = sm.sessionSubtotal(sm.active)
  const activeTotal = sm.sessionTotal(sm.active)
  const totalActive = sm.sessions.reduce((t, s) => t + sm.sessionTotal(s), 0)

  function handleAdd(product: Product) {
    const item: PosCartItem = {
      uid: '',
      product_id: product.id,
      label: product.name,
      category: product.category,
      price: toNumber(product.sale_price),
      kind: 'product',
      department: 'bar',
      has_stock: true,
      quantity: 1,
    }
    sm.addItem(sm.activeId, item)
  }

  async function handleConfirmPayment(method: string, discount: number, note: string) {
    const t: Transaction = {
      id: `txn-bar-${Date.now()}`,
      operational_session_id: sm.active.id,
      customer_name: sm.active.clientName,
      customer_id: sm.active.customerId,
      responsible_employee_id: sm.active.responsibleId,
      label: accountLabel(sm.active.label, sm.active.clientName),
      source: 'bar',
      items: sm.active.items,
      payment_method: method,
      subtotal,
      discount,
      total: Math.max(0, subtotal - discount),
      created_at: Date.now(),
      status: method === 'Crédito' ? 'pending' : 'completed',
      note,
    }
    const sale = await onTransactionComplete(t)
    sm.closeSession(sm.active.id)
    return sale
  }

  return (
    <section className="dept-view">
      <div className="dept-view__header">
        <div>
          <p className="eyebrow">Bar</p>
          <h3 className="section-title" style={{ margin: 0 }}>Atendimento e comendas</h3>
        </div>
        <div style={{ display: 'flex', gap: '0.6rem', alignItems: 'center', flexWrap: 'wrap' }}>
          <span className="chip">{sm.sessions.length} mesa{sm.sessions.length !== 1 ? 's' : ''}</span>
          {totalActive > 0 && <span className="chip">{formatCurrency(totalActive)} em aberto</span>}
          <button type="button" className="ghost-button" onClick={() => setShowHistory(true)}>Histórico</button>
          <button type="button" className="ghost-button" onClick={() => setShowCalc(true)}>🧮 Calculadora</button>
          <button type="button" className="primary-button" onClick={() => sm.addSession()}>+ Nova Mesa</button>
        </div>
      </div>

      <div className="dept-layout">
        {/* ── Column 1: Sessions ── */}
        <aside className="dept-col dept-sessions-col">
          <div className="dept-sessions-header">
            <span className="dept-sessions-title">Mesas</span>
            <button type="button" className="dept-sessions-new" onClick={() => sm.addSession()}>+ Nova</button>
          </div>
          <div className="dept-sessions-list">
            {sm.sessions.map((session) => {
              const tot = sm.sessionTotal(session)
              const isActive = session.id === sm.activeId
              const sub = sm.sessionSubtotal(session)
              return (
                <button
                  key={session.id}
                  type="button"
                  className={`session-card${isActive ? ' is-active' : ''}${session.items.length === 0 ? '' : ' session-card--has-items'}`}
                  onClick={() => sm.setActiveId(session.id)}
                >
                  <span className="session-card__label">
                    {editingLabel === session.id ? (
                      <input
                        className="session-label-input"
                        value={labelDraft}
                        autoFocus
                        onClick={(e) => e.stopPropagation()}
                        onChange={(e) => setLabelDraft(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') { sm.renameSession(session.id, labelDraft); setEditingLabel(null) }
                          if (e.key === 'Escape') setEditingLabel(null)
                        }}
                        onBlur={() => { sm.renameSession(session.id, labelDraft); setEditingLabel(null) }}
                      />
                    ) : (
                      <span
                        onDoubleClick={(e) => {
                          e.stopPropagation()
                          setLabelDraft(session.label)
                          setEditingLabel(session.id)
                        }}
                        title="Duplo clique para renomear"
                      >
                        {session.label}
                      </span>
                    )}
                  </span>
                  {session.clientName && <span className="session-card__client">{session.clientName}</span>}
                  <span className="session-card__meta">
                    {session.items.length > 0 ? `${session.items.length} item(s)` : 'Vazia'}
                  </span>
                  {sub > 0 && (
                    <div className="session-card__amounts">
                      {session.discount > 0 && (
                        <span className="session-card__discount">−{formatCurrency(session.discount)}</span>
                      )}
                      <span className="session-card__total">{formatCurrency(tot)}</span>
                    </div>
                  )}
                </button>
              )
            })}
          </div>
        </aside>

        {/* ── Column 2: Catalog ── */}
        <main className="dept-col dept-catalog-col">
          <div className="dept-catalog-search">
            <input
              type="search"
              className="touch-input"
              placeholder="Pesquisar produto..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{ width: '100%' }}
            />
          </div>
          <div className="dept-catalog-body">
            {activeProducts.length === 0 ? (
              <p style={{ color: 'var(--muted)', padding: '1rem' }}>Nenhum produto disponível para o bar.</p>
            ) : (
              <>
                <div className="dept-category-strip" aria-label="Categorias">
                  {categories.map((category) => (
                    <button
                      key={category.key}
                      type="button"
                      className={`dept-category-card ${catTone(category.label)}${currentCategory === category.key ? ' is-active' : ''}`}
                      onClick={() => setSelectedCategory(category.key)}
                    >
                      <strong>{category.label}</strong>
                      <span>{category.count} {category.count === 1 ? 'item' : 'itens'}</span>
                    </button>
                  ))}
                </div>
                <div className="dept-catalog-section">
                  <h4 className="dept-catalog-section__title">{search ? 'Resultados' : currentCategory}</h4>
                  <div className="dept-product-list">
                    {visibleProducts.map((product) => (
                      <button key={product.id} type="button" className="dept-product-list__item" onClick={() => handleAdd(product)}>
                        <span className={`dept-product-list__icon ${catTone(currentCategory)}`}>
                          <img
                            src={product.image_url || '/branding/placeholders/product-default.svg'}
                            alt=""
                            onError={(e) => { ;(e.target as HTMLImageElement).src = '/branding/placeholders/product-default.svg' }}
                          />
                        </span>
                        <span className="dept-product-list__details">
                          <strong>{product.name}</strong>
                          <small>{toNumber(product.stock_quantity) > 0 ? `Stock: ${product.stock_quantity}` : 'Sem stock'}</small>
                        </span>
                        <strong className="dept-product-list__price">{formatCurrency(toNumber(product.sale_price))}</strong>
                        <span className="dept-product-list__add">+</span>
                      </button>
                    ))}
                  </div>
                  {visibleProducts.length === 0 && search && (
                    <p style={{ color: 'var(--muted)', padding: '1rem' }}>Sem resultados para "{search}".</p>
                  )}
                </div>
              </>
            )}
          </div>
        </main>

        {/* ── Column 3: Cart ── */}
        <aside className="dept-col dept-cart-col">
          <div className="dept-cart-header">
            <div className="dept-cart-header__left">
              <strong>{sm.active.label}</strong>
              {sm.active.clientName && <span className="dept-cart-header__client">{sm.active.clientName}</span>}
            </div>
            <div className="dept-cart-header__actions">
              {sm.active.items.length > 1 && (
                <button type="button" className="dept-cart-action-btn" onClick={() => setSplitMode('split')}>Dividir</button>
              )}
              {(sm.others.length > 0 || sm.sessions.some((item) => item.id !== sm.activeId && item.items.length > 0)) && (
                <button type="button" className="dept-cart-action-btn" onClick={() => setSplitMode('merge')}>Juntar</button>
              )}
            </div>
          </div>

          <div className="dept-cart-meta">
            <ClientField
              key={sm.activeId}
              session={sm.active}
              customers={customers}
              related={sm.related}
              onChange={(meta) => sm.setMeta(sm.activeId, meta)}
              onCreate={onCreateCustomer}
              onMerge={(id) => sm.mergeSessions(sm.activeId, [id])}
            />
            {promotions.offer > 0 && promotions.statuses.map((status) => <LoyaltyCard key={status.id} status={status} />)}
            <select className="touch-input" value={sm.active.responsibleId ?? ''} onChange={(e) => sm.setMeta(sm.activeId, { responsibleId: e.target.value || undefined })}>
              <option value="">Empregado responsável</option>
              {employees.filter(e => e.is_active_employee && (e.department === 'bar' || e.department === 'management')).map(e => <option key={e.id} value={e.id}>{e.user.display_name || e.user.email}</option>)}
            </select>
            <select className="touch-input" value={sm.active.status ?? 'open'} onChange={(e) => sm.setMeta(sm.activeId, { status: e.target.value as typeof sm.active.status })}><option value="open">Livre / aberta</option><option value="waiting">Ocupada</option><option value="in_progress">Em atendimento</option><option value="paused">Pausada</option><option value="awaiting_payment">Aguardando pagamento</option></select>
          </div>

          <div className="dept-cart-items">
            {sm.active.items.length === 0 ? (
              <p className="dept-cart-empty">Toque num produto para adicionar.</p>
            ) : sm.active.items.map((item) => (
              <div key={item.uid} className="dept-cart-item">
                <div className="dept-cart-item__info">
                  <span className="dept-cart-item__name">{item.label}</span>
                  <span className="dept-cart-item__line-total">{formatCurrency(item.price * item.quantity)}</span>
                </div>
                <div className="dept-cart-item__controls">
                  <button type="button" className="qty-btn qty-btn--minus" onClick={() => sm.adjustQty(sm.activeId, item.uid, -1)}>−</button>
                  <span className="qty-value">{item.quantity}</span>
                  <button type="button" className="qty-btn qty-btn--plus" onClick={() => sm.adjustQty(sm.activeId, item.uid, +1)}>+</button>
                </div>
              </div>
            ))}
          </div>

          <div className="dept-cart-discount">
            <label className="dept-cart-discount__label">Desconto (MT)</label>
            <input
              type="number"
              className="touch-input"
              min="0"
              max={subtotal}
              value={sm.active.discount || ''}
              placeholder="0"
              disabled={!canApplyDiscount}
              onChange={(e) => sm.setDiscount(sm.activeId, toNumber(e.target.value))}
              style={{ width: '120px', textAlign: 'right' }}
            />
          </div>

          <div className="dept-cart-footer">
            <div className="dept-cart-total">
              {sm.active.discount > 0 && (
                <div className="dept-cart-subtotal">
                  <span>Subtotal</span>
                  <span>{formatCurrency(subtotal)}</span>
                </div>
              )}
              {sm.active.discount > 0 && (
                <div className="dept-cart-subtotal dept-cart-subtotal--discount">
                  <span>Desconto</span>
                  <span>−{formatCurrency(sm.active.discount)}</span>
                </div>
              )}
              {promotions.offer > 0 && (
                <div className="dept-cart-subtotal dept-cart-subtotal--discount">
                  <span>{promotions.offerName}</span>
                  <span>−{formatCurrency(promotions.offer)}</span>
                </div>
              )}
              <div className="dept-cart-total-row">
                <span>Total</span>
                <strong>{formatCurrency(Math.max(0, activeTotal - promotions.offer))}</strong>
              </div>
            </div>
            <button
              type="button"
              className="dept-pay-btn"
              disabled={sm.active.items.length === 0}
              onClick={() => setShowPayment(true)}
            >
              💳 Pagar
            </button>
            {sm.sessions.length > 1 && sm.active.items.length === 0 && (
              <button
                type="button"
                className="ghost-button"
                style={{ marginTop: '0.4rem', fontSize: '0.82rem' }}
                onClick={() => sm.closeSession(sm.activeId)}
              >
                Fechar mesa
              </button>
            )}
          </div>
        </aside>
      </div>

      {showHistory && (
        <AccountHistory
          accessToken={accessToken}
          department="bar"
          onOpen={(id) => { if (sm.sessions.some((item) => item.id === id)) { sm.setActiveId(id); setShowHistory(false) } }}
          onMarkAsPaid={onMarkAsPaid}
          onClose={() => setShowHistory(false)}
        />
      )}

      {showCalc && <CalculatorModal onClose={() => setShowCalc(false)} />}

      {showPayment && (
        <PaymentModal
          accessToken={accessToken}
          customerId={sm.active.customerId}
          label={accountLabel(sm.active.label, sm.active.clientName)}
          source="bar"
          items={sm.active.items}
          initialDiscount={sm.active.discount}
          canApplyDiscount={canApplyDiscount}
          onConfirm={handleConfirmPayment}
          onClose={() => setShowPayment(false)}
        />
      )}

      {splitMode && (
        <SplitMergeModal
          mode={splitMode}
          active={sm.active}
          sessions={sm.sessions}
          others={sm.others}
          onSplit={(uids) => { sm.splitSession(sm.activeId, uids); setSplitMode(null) }}
          onMerge={async (ids) => { await sm.mergeSessions(sm.activeId, ids); setSplitMode(null) }}
          onClose={() => setSplitMode(null)}
        />
      )}
    </section>
  )
}
