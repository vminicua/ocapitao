from rest_framework.routers import DefaultRouter

from accounts.views import EmployeeViewSet, PermissionViewSet, RoleViewSet, UserViewSet
from bar.views import ProductCategoryViewSet, ProductViewSet
from barbershop.views import AppointmentViewSet, ScheduleBlockViewSet, ServiceCategoryViewSet, ServiceViewSet
from carwash.views import VehicleViewSet
from customers.views import CustomerViewSet, LoyaltyLedgerViewSet, LoyaltyProgramViewSet, PromotionRedemptionViewSet, PromotionViewSet
from inventory.views import PurchaseOrderItemViewSet, PurchaseOrderViewSet, StockBalanceViewSet, StockCountLineViewSet, StockCountViewSet, StockLocationViewSet, StockLotViewSet, StockMovementViewSet, StockTransferViewSet, SupplierViewSet
from pos.views import CashMovementViewSet, CashSessionViewSet, CommissionViewSet, OperationalSessionViewSet, PaymentViewSet, SaleItemViewSet, SaleViewSet
from reports.views import DailySnapshotViewSet
from settings_app.views import SettingsViewSet
from sync.views import SyncLogViewSet, SyncQueueViewSet

router = DefaultRouter()
router.register("permissions", PermissionViewSet)
router.register("roles", RoleViewSet)
router.register("users", UserViewSet)
router.register("employees", EmployeeViewSet)
router.register("customers", CustomerViewSet)
router.register("loyalty-programs", LoyaltyProgramViewSet)
router.register("promotions", PromotionViewSet)
router.register("promotion-redemptions", PromotionRedemptionViewSet)
router.register("loyalty-ledger", LoyaltyLedgerViewSet)
router.register("service-categories", ServiceCategoryViewSet)
router.register("services", ServiceViewSet)
router.register("appointments", AppointmentViewSet)
router.register("schedule-blocks", ScheduleBlockViewSet)
router.register("product-categories", ProductCategoryViewSet)
router.register("products", ProductViewSet)
router.register("stock-movements", StockMovementViewSet)
router.register("suppliers", SupplierViewSet)
router.register("stock-locations", StockLocationViewSet)
router.register("stock-balances", StockBalanceViewSet)
router.register("purchase-orders", PurchaseOrderViewSet)
router.register("purchase-order-items", PurchaseOrderItemViewSet)
router.register("stock-lots", StockLotViewSet)
router.register("stock-counts", StockCountViewSet)
router.register("stock-count-lines", StockCountLineViewSet)
router.register("stock-transfers", StockTransferViewSet)
router.register("vehicles", VehicleViewSet)
router.register("cash-sessions", CashSessionViewSet)
router.register("cash-movements", CashMovementViewSet)
router.register("operational-sessions", OperationalSessionViewSet)
router.register("sales", SaleViewSet)
router.register("sale-items", SaleItemViewSet)
router.register("payments", PaymentViewSet)
router.register("commissions", CommissionViewSet)
router.register("daily-snapshots", DailySnapshotViewSet)
router.register("settings", SettingsViewSet)
router.register("sync-queue", SyncQueueViewSet)
router.register("sync-logs", SyncLogViewSet)
