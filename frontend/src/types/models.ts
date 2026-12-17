export type ModuleId =
  | 'menu'
  | 'dashboard'
  | 'agenda'
  | 'barbershop'
  | 'bar'
  | 'carwash'
  | 'caixa'
  | 'stock'
  | 'customers'
  | 'reports'
  | 'settings'

export type DepartmentId = 'bar' | 'barbershop' | 'carwash' | 'shared'
export type EmployeeDepartment = DepartmentId | 'management' | 'cashier'
export type ProductItemType = 'resale' | 'consumable' | 'supply'
export type ProductUnit = 'unit' | 'bottle' | 'pack' | 'box' | 'liter' | 'milliliter' | 'kilogram'
export type StockMovementType = 'entry' | 'exit' | 'adjustment'
export type StockReferenceType = 'purchase' | 'sale' | 'internal_use' | 'loss' | 'adjustment' | 'transfer'

export interface SyncState {
  online: boolean
  api_online?: boolean
  remote_api_online?: boolean
  database_online?: boolean
  postgres_online?: boolean
  has_cloud_credentials?: boolean
  pending_count: number
  /** Envios em conflito ou que falharam de vez. */
  attention_count?: number
  mode: string
  label?: string
  last_error?: string
}

export interface DashboardSummary {
  data: string
  total_vendas: number | string
  totais_por_area: Record<string, number | string>
  servicos_pendentes: number
  caixa_aberto: boolean
  estado_sincronizacao: SyncState
  ultima_sincronizacao?: string | null
}

export interface Product {
  id: string
  category?: string
  category_id?: string
  department: DepartmentId
  item_type: ProductItemType
  name: string
  sku: string
  barcode?: string
  unit: ProductUnit
  sale_price: number | string
  cost_price?: number | string
  stock_quantity: number | string
  low_stock_threshold: number | string
  reorder_quantity?: number | string
  supplier_name?: string
  storage_location?: string
  image_url?: string
  notes?: string
  category_name?: string
  subcategory_name?: string
  category_path?: string
  low_stock?: boolean
  active: boolean
}

export interface Service {
  id: string
  department: 'barbershop' | 'carwash'
  category: string
  subcategory?: string
  category_ref?: string | null
  category_ref_id?: string | null
  category_ref_name?: string
  name: string
  duration_minutes: number
  price: number | string
  active: boolean
  description?: string
}

export interface Customer {
  id: string
  full_name: string
  phone: string
  email?: string
  address?: string
  birth_date?: string | null
  preferred_barber?: string | null
  loyalty_points: number
  preferred_barber_name?: string
  notes?: string
  active?: boolean
}

export interface Appointment {
  id: string
  department: 'barbershop' | 'carwash'
  customer_name: string
  customer_id?: string
  customer_phone?: string
  employee_name: string
  employee_id?: string
  service_name: string
  service_id?: string
  extra_service_ids?: string[]
  scheduled_for: string
  ends_at: string
  duration_minutes?: number | null
  cancel_reason?: string
  series_id?: string | null
  status: string
  payment_status: string
  walk_in: boolean
  price: number | string
  notes?: string
}

export interface Availability {
  date: string
  closed: boolean
  opens_at: string | null
  closes_at: string | null
  slots: Array<{ start: string; employee_ids: string[] }>
  blocks: Array<{ id: string; employee_id: string | null; reason: string; starts_at: string; ends_at: string }>
}

export interface ScheduleBlock {
  id: string
  employee_id: string | null
  employee_name: string
  starts_at: string
  ends_at: string
  repeats_weekly: boolean
  repeat_until: string | null
  reason: string
}

export interface Vehicle {
  id: string
  customer_name: string
  customer_id?: string
  registration_number: string
  brand: string
  model: string
  color?: string
}

export interface AppSettings {
  id: string
  business_name: string
  legal_name: string
  nuit: string
  address: string
  city: string
  country: string
  phone: string
  email: string
  currency_code: string
  currency_symbol: string
  timezone: string
  tax_rate: number | string
  appointment_slot_minutes: number
  receipt_header: string
  receipt_footer: string
  printer_name: string
  business_hours: string
  opening_time: string
  closing_time: string
  closed_weekdays: number[]
  backup_folder: string
  ssh_tunnel_command: string
  sync_interval_seconds: number
  auto_sync_enabled: boolean
  enable_barbershop_module: boolean
  enable_bar_module: boolean
  enable_carwash_module: boolean
  enable_pos_module: boolean
  enable_reports_module: boolean
  allow_walk_in: boolean
  enable_low_stock_alerts: boolean
  allow_negative_stock: boolean
  require_pin_on_sale: boolean
  default_markup_percent: number | string
  default_commission_percent: number | string
  dark_mode: boolean
}

export interface PermissionDefinition {
  id: string
  module: string
  code: string
  name: string
  description: string
}

export interface RoleSummary {
  id?: string
  code: string
  name: string
  description?: string
  permissions?: PermissionDefinition[]
}

export interface RoleRecord {
  id: string
  code: string
  name: string
  description: string
  permissions: PermissionDefinition[]
}

export interface AuthUser {
  id: number
  username: string
  display_name?: string
  email: string
  first_name: string
  last_name: string
  phone: string
  role?: RoleSummary | null
  force_password_change: boolean
  is_superuser?: boolean
}

export interface LoginUserOption {
  id: number
  username: string
  display_name: string
  role_name?: string
}

export interface AuthSession {
  accessToken: string | null
  refreshToken: string | null
  user: AuthUser | null
}

export interface UserRecord {
  id: number
  username: string
  display_name?: string
  email: string
  first_name: string
  last_name: string
  phone: string
  role?: RoleRecord | null
  force_password_change: boolean
  is_active: boolean
  is_staff: boolean
  is_superuser?: boolean
  is_online: boolean
  department?: EmployeeDepartment | null
  title?: string
  commission_rate?: number | string
  is_active_employee?: boolean
  hire_date?: string | null
  employee_notes?: string
  created_at?: string
  updated_at?: string
}

export interface ProductCategory {
  id: string
  department?: DepartmentId
  parent?: string | null
  parent_id?: string | null
  parent_name?: string
  name: string
  description: string
  active?: boolean
  child_count?: number
  full_name?: string
  created_at?: string
  updated_at?: string
}

export interface ServiceCategory {
  id: string
  department: 'barbershop' | 'carwash'
  parent?: string | null
  parent_id?: string | null
  parent_name?: string
  name: string
  description: string
  active: boolean
  child_count?: number
  full_name?: string
  created_at?: string
  updated_at?: string
}

export interface PosCartItem {
  uid: string
  product_id?: string
  service_id?: string
  label: string
  category?: string
  price: number
  kind: 'product' | 'service'
  department: 'bar' | 'barbershop' | 'carwash'
  has_stock: boolean
  quantity: number
}

export interface Comanda {
  id: string
  label: string
  items: PosCartItem[]
  source: 'bar' | 'barbershop' | 'carwash' | 'pos'
  created_at: number
}

export interface Transaction {
  id: string
  operational_session_id?: string
  customer_name?: string
  customer_id?: string
  vehicle_id?: string
  responsible_employee_id?: string
  label: string
  source: 'bar' | 'barbershop' | 'carwash'
  items: PosCartItem[]
  payment_method: string
  subtotal: number
  discount: number
  total: number
  created_at: number
  status: 'completed' | 'pending'
  note?: string
}

export interface Promotion {
  id: string
  name: string
  description: string
  department: 'bar' | 'barbershop' | 'carwash'
  eligible_services: Array<{ id: string; name: string }>
  threshold_count: number
  max_redemptions_per_period: number
  reward_type: 'free_eligible_services' | 'percentage' | 'fixed'
  reward_value: number | string
  starts_on: string | null
  ends_on: string | null
  active: boolean
}

/** Situação do cliente numa promoção e desconto que a conta atual vai ter. */
export interface PromotionStatus {
  id: string
  name: string
  paid: number
  threshold: number
  free_used: number
  free_limit: number
  free_units: number
  discount: string
}

export interface SaleRecord {
  id: string
  department: 'bar' | 'barbershop' | 'carwash'
  label: string
  customer_name: string
  customer_id?: string
  subtotal: number | string
  discount_amount: number | string
  total_amount: number | string
  amount_paid: number | string
  balance_due: number | string
  payment_status: 'pending' | 'partial' | 'paid'
  status: 'draft' | 'completed' | 'cancelled'
  offers?: Array<{ name: string; free_units: number; discount_amount: string }>
  receipt_number?: string
  notes?: string
  created_at: string
  items: Array<{
    id: string
    product_id?: string | null
    service_id?: string | null
    description: string
    item_type: 'product' | 'service'
    quantity: number | string
    unit_price: number | string
    total_price: number | string
  }>
  payments: Array<{
    id: string
    method: 'cash' | 'card' | 'mpesa' | 'transfer' | 'other'
    amount: number | string
    paid_at: string
    reference?: string
  }>
}

export interface EmployeeRecord {
  id: string
  department: EmployeeDepartment
  title?: string
  commission_rate: number | string
  is_active_employee: boolean
  user: { id: number; display_name?: string; first_name: string; last_name: string; email: string; role?: { code: string } | null }
}

export interface CashSessionRecord {
  id: string
  opened_at: string
  closed_at?: string | null
  opening_amount: number | string
  closing_amount: number | string
  expected_amount: number | string
  status: 'open' | 'closed'
  opened_by_name?: string
  notes?: string
}

export interface CommissionRecord {
  id: string
  sale: string
  sale_label: string
  employee: string
  employee_name: string
  basis_amount: number | string
  rate: number | string
  amount: number | string
  status: 'accrued' | 'paid' | 'reversed'
  created_at: string
}

export interface AnalyticsReport {
  date_from: string
  date_to: string
  revenue: number | string
  discounts: number | string
  average_ticket: number | string
  sales_count: number
  debts: number | string
  cancelled_count: number
  inventory_units: number | string
  inventory_value: number | string
  low_stock_count: number
  internal_consumption: number | string
  losses: number | string
  commissions: number | string
  by_department: Array<{ department: string; total: number | string; count: number }>
  by_payment: Array<{ method: string; total: number | string; count: number }>
  top_items: Array<{ description: string; item_type: string; quantity: number | string; total: number | string }>
}

export interface SaleReceipt {
  number: string
  issued_at: string
  copy: number
  business: { name: string; legal_name: string; nuit: string; address: string; phone: string; header: string; footer: string }
  customer: string
  operator: string
  items: SaleRecord['items']
  payments: SaleRecord['payments']
  subtotal: number | string
  discount: number | string
  total: number | string
  tax_rate: number | string
  tax_included: number | string
  status: string
}

export interface BackupRecord {
  file: string
  sha256: string
  created_at: string
  reason: string
}

export interface SyncQueueRecord {
  id: number
  model_label: string
  object_id: string
  action: string
  status: 'pending' | 'synced' | 'conflict' | 'failed'
  attempts: number
  last_error?: string
}

export interface OperationalSessionRecord {
  id: string
  department: 'bar' | 'barbershop' | 'carwash'
  label: string
  client_name?: string
  customer?: string | null
  vehicle?: string | null
  responsible?: string | null
  responsible_name?: string
  phone?: string
  vehicle_plate?: string
  items: PosCartItem[]
  discount_amount: number | string
  status: 'open' | 'completed' | 'cancelled'
  created_at: string
}

export interface AccountHistoryEntry {
  id: string
  state: 'open' | 'paid' | 'debt' | 'cancelled' | 'merged'
  department: 'bar' | 'barbershop' | 'carwash'
  label: string
  customer: string
  phone: string
  responsible: string
  at: string
  receipt_number: string
  items: Array<{ label: string; quantity: string; total: string }>
  payments: Array<{ method: string; amount: string; paid_at: string }>
  subtotal: string
  discount: string
  total: string
  balance_due: string
  notes: string
}

export interface StockMovement {
  id: string
  product?: string
  product_id?: string
  product_name: string
  product_department?: DepartmentId
  product_item_type?: ProductItemType
  movement_type: StockMovementType
  reference_type: StockReferenceType
  reference_code: string
  quantity: number | string
  unit_cost: number | string
  stock_before: number | string
  stock_after: number | string
  notes: string
  created_by?: number | null
  created_by_id?: number | null
  created_by_name?: string
  created_at?: string
  updated_at?: string
  deleted_at?: string | null
}
