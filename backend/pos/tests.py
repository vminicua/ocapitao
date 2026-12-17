from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import Employee, Permission, Role, User
from bar.models import Product, ProductCategory
from barbershop.models import Appointment, Service
from customers.loyalty import ensure_vip_card
from customers.models import Customer, LoyaltyLedger, LoyaltyProgram, Promotion, PromotionRedemption
from inventory.models import StockMovement

from .models import CashSession, Commission, OperationalSession, Payment, Sale


class CompleteSaleTests(APITestCase):
    def setUp(self):
        permission = Permission.objects.create(module="pos", code="pos.manage", name="Gerir POS")
        role = Role.objects.create(code="cashier-test", name="Cashier Test")
        role.permissions.add(permission, Permission.objects.get(code="sales.cancel"), Permission.objects.get(code="sales.discount"))
        self.user = User.objects.create_user(email="cashier@test.local", password="1122", role=role)
        self.client.force_authenticate(self.user)
        category = ProductCategory.objects.create(name="Bebidas", department=ProductCategory.Department.BAR)
        self.product = Product.objects.create(
            category=category,
            department=Product.Department.BAR,
            item_type=Product.ItemType.RESALE,
            name="Água",
            sku="POS-WATER-001",
            unit=Product.Unit.BOTTLE,
            sale_price=Decimal("75.00"),
            cost_price=Decimal("40.00"),
            stock_quantity=Decimal("10.00"),
            low_stock_threshold=Decimal("2.00"),
        )

    def open_cash(self, opening_amount="1000.00"):
        response = self.client.post("/api/cash-sessions/open/", {"opening_amount": opening_amount}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        return response

    def sale_payload(self, method="Dinheiro", quantity="2.00"):
        return {
            "department": "bar",
            "label": "Mesa 1",
            "discount_amount": "10.00",
            "payment_method": method,
            "items": [{"product_id": str(self.product.id), "quantity": quantity}],
        }

    def test_complete_paid_sale_is_atomic_and_decrements_stock(self):
        self.open_cash()
        response = self.client.post("/api/sales/complete/", self.sale_payload(), format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        sale = Sale.objects.get(pk=response.data["id"])
        self.product.refresh_from_db()
        self.assertEqual(sale.subtotal, Decimal("150.00"))
        self.assertEqual(sale.total_amount, Decimal("140.00"))
        self.assertEqual(sale.amount_paid, Decimal("140.00"))
        self.assertEqual(sale.balance_due, Decimal("0.00"))
        self.assertEqual(sale.payment_status, Sale.PaymentStatus.PAID)
        self.assertEqual(self.product.stock_quantity, Decimal("8.00"))
        self.assertEqual(Payment.objects.get(sale=sale).amount, Decimal("140.00"))
        movement = StockMovement.objects.get(reference_code=str(sale.id))
        self.assertEqual(movement.stock_before, Decimal("10.00"))
        self.assertEqual(movement.stock_after, Decimal("8.00"))

    def test_credit_sale_creates_real_balance_without_payment(self):
        self.open_cash()
        response = self.client.post("/api/sales/complete/", self.sale_payload(method="Crédito"), format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        sale = Sale.objects.get(pk=response.data["id"])
        self.assertEqual(sale.amount_paid, Decimal("0.00"))
        self.assertEqual(sale.balance_due, Decimal("140.00"))
        self.assertEqual(sale.payment_status, Sale.PaymentStatus.PENDING)
        self.assertFalse(Payment.objects.filter(sale=sale).exists())

    def test_sale_without_open_cash_is_rejected_without_side_effects(self):
        response = self.client.post("/api/sales/complete/", self.sale_payload(), format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, Decimal("10.00"))
        self.assertFalse(Sale.objects.exists())
        self.assertFalse(StockMovement.objects.exists())

    def test_insufficient_stock_rolls_back_sale_and_movement(self):
        self.open_cash()
        response = self.client.post("/api/sales/complete/", self.sale_payload(quantity="20.00"), format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, Decimal("10.00"))
        self.assertFalse(Sale.objects.exists())
        self.assertFalse(StockMovement.objects.exists())

    def test_cash_close_calculates_expected_cash(self):
        opened = self.open_cash("1000.00")
        self.client.post("/api/sales/complete/", self.sale_payload(), format="json")
        response = self.client.post(
            f"/api/cash-sessions/{opened.data['id']}/close/",
            {"closing_amount": "1140.00"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        session = CashSession.objects.get(pk=opened.data["id"])
        self.assertEqual(session.expected_amount, Decimal("1140.00"))
        self.assertEqual(session.closing_amount, Decimal("1140.00"))
        self.assertEqual(session.status, CashSession.Status.CLOSED)

    def test_receive_credit_payment_persists_payment_and_clears_balance(self):
        self.open_cash()
        created = self.client.post("/api/sales/complete/", self.sale_payload(method="Crédito"), format="json")
        response = self.client.post(
            f"/api/sales/{created.data['id']}/receive-payment/", {"method": "mpesa"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        sale = Sale.objects.get(pk=created.data["id"])
        self.assertEqual(sale.balance_due, Decimal("0.00"))
        self.assertEqual(sale.amount_paid, Decimal("140.00"))
        self.assertEqual(sale.payment_status, Sale.PaymentStatus.PAID)
        self.assertEqual(Payment.objects.get(sale=sale).method, Payment.Method.MPESA)

    def test_cancel_sale_restores_stock_once(self):
        self.open_cash()
        created = self.client.post("/api/sales/complete/", self.sale_payload(), format="json")
        endpoint = f"/api/sales/{created.data['id']}/cancel/"

        response = self.client.post(endpoint, {}, format="json")
        second_response = self.client.post(endpoint, {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(second_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, Decimal("10.00"))
        self.assertEqual(StockMovement.objects.filter(reference_code=created.data["id"]).count(), 2)

    def test_operational_session_snapshot_persists_and_closes_missing_sessions(self):
        first = self.client.post(
            "/api/operational-sessions/snapshot/",
            {
                "department": "bar",
                "sessions": [{
                    "label": "Mesa 1", "client_name": "Ana", "items": [],
                    "discount_amount": "0.00", "status": "open",
                }],
            },
            format="json",
        )
        self.assertEqual(first.status_code, status.HTTP_200_OK)
        session_id = first.data[0]["id"]

        listed = self.client.get("/api/operational-sessions/?department=bar&status=open")
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual(listed.data["results"][0]["client_name"], "Ana")

        cleared = self.client.post(
            "/api/operational-sessions/snapshot/", {"department": "bar", "sessions": []}, format="json"
        )
        self.assertEqual(cleared.status_code, status.HTTP_200_OK)
        self.assertEqual(OperationalSession.objects.get(pk=session_id).status, OperationalSession.Status.CANCELLED)

    def test_sale_generates_and_cancellation_reverses_commission(self):
        employee = Employee.objects.create(
            user=self.user, department=Employee.Department.BAR, commission_rate=Decimal("10.00")
        )
        self.open_cash()
        payload = self.sale_payload()
        payload["responsible_employee_id"] = str(employee.id)
        created = self.client.post("/api/sales/complete/", payload, format="json")
        commission = Commission.objects.get(sale_id=created.data["id"])
        self.assertEqual(commission.amount, Decimal("14.00"))

        self.client.post(f"/api/sales/{created.data['id']}/cancel/", {}, format="json")
        commission.refresh_from_db()
        self.assertEqual(commission.status, Commission.Status.REVERSED)

    def test_pos_operator_without_sensitive_permissions_cannot_discount_or_cancel(self):
        self.open_cash()
        restricted_role = Role.objects.create(code="restricted-pos", name="POS restrito")
        restricted_role.permissions.add(Permission.objects.get(code="pos.manage"))
        restricted = User.objects.create_user(email="restricted-pos@test.local", password="1122", role=restricted_role)
        self.client.force_authenticate(restricted)
        discounted = self.client.post("/api/sales/complete/", self.sale_payload(), format="json")
        self.assertEqual(discounted.status_code, status.HTTP_400_BAD_REQUEST)
        payload = self.sale_payload()
        payload["discount_amount"] = "0.00"
        created = self.client.post("/api/sales/complete/", payload, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        cancelled = self.client.post(f"/api/sales/{created.data['id']}/cancel/", {}, format="json")
        self.assertEqual(cancelled.status_code, status.HTTP_403_FORBIDDEN)

    def test_fifth_monthly_cut_is_free_and_cancel_reverses_benefits(self):
        service = Service.objects.create(department="barbershop", category="Cortes", name="Corte", price=Decimal("200"))
        customer = Customer.objects.create(full_name="Cliente Fiel", phone="840000000")
        promotion = Promotion.objects.create(name="5.º corte grátis", department="barbershop", threshold_count=4)
        promotion.eligible_services.add(service)
        LoyaltyProgram.objects.create(points_per_currency=Decimal("0.1"))
        self.open_cash()
        last = None
        for index in range(5):
            last = self.client.post("/api/sales/complete/", {"department": "barbershop", "label": f"Cadeira {index + 1}", "customer_id": str(customer.id), "payment_method": "Dinheiro", "items": [{"service_id": str(service.id), "quantity": "1"}]}, format="json")
            self.assertEqual(last.status_code, status.HTTP_201_CREATED)
        sale = Sale.objects.get(pk=last.data["id"])
        customer.refresh_from_db()
        self.assertEqual(sale.discount_amount, Decimal("200"))
        self.assertEqual(sale.total_amount, Decimal("0"))
        self.assertEqual(PromotionRedemption.objects.get(sale=sale).discount_amount, Decimal("200"))
        self.assertEqual(customer.loyalty_points, 80)
        receipt = self.client.get(f"/api/sales/{sale.id}/receipt/?reprint=true")
        self.assertEqual(receipt.status_code, status.HTTP_200_OK)
        self.assertEqual(receipt.data["number"], sale.receipt_number)
        self.client.post(f"/api/sales/{sale.id}/cancel/", {}, format="json")
        customer.refresh_from_db()
        self.assertEqual(customer.loyalty_points, 80)
        self.assertIsNotNone(PromotionRedemption.objects.get(sale=sale).reversed_at)
        self.assertFalse(LoyaltyLedger.objects.filter(sale=sale, entry_type=LoyaltyLedger.EntryType.EARN).exists())

    def test_credit_from_closed_session_is_collected_in_current_session(self):
        first = self.open_cash("0.00")
        sale = self.client.post("/api/sales/complete/", self.sale_payload(method="Crédito"), format="json")
        self.client.post(f"/api/cash-sessions/{first.data['id']}/close/", {"closing_amount": "0"}, format="json")

        endpoint = f"/api/sales/{sale.data['id']}/receive-payment/"
        self.assertEqual(self.client.post(endpoint, {"method": "cash"}, format="json").status_code, 400)
        second = self.open_cash("100.00")
        self.assertEqual(self.client.post(endpoint, {"method": "cash"}, format="json").status_code, 200)

        closed = self.client.post(f"/api/cash-sessions/{second.data['id']}/close/", {"closing_amount": "240"}, format="json")
        self.assertEqual(Decimal(closed.data["expected_amount"]), Decimal("240.00"))

    def test_unknown_records_and_invalid_amounts_are_client_errors(self):
        missing = "00000000-0000-4000-8000-000000000000"
        self.assertEqual(self.client.post(f"/api/sales/{missing}/cancel/", {}, format="json").status_code, 404)
        self.assertEqual(self.client.post(f"/api/sales/{missing}/receive-payment/", {}, format="json").status_code, 404)
        self.assertEqual(self.client.get(f"/api/sales/{missing}/receipt/").status_code, 404)
        self.assertEqual(self.client.post(f"/api/cash-sessions/{missing}/close/", {}, format="json").status_code, 404)
        self.assertEqual(self.client.post("/api/cash-sessions/open/", {"opening_amount": "abc"}, format="json").status_code, 400)
        opened = self.open_cash()
        self.assertEqual(
            self.client.post(f"/api/cash-sessions/{opened.data['id']}/close/", {"closing_amount": "-5"}, format="json").status_code, 400
        )

    def test_receipt_shows_registered_customer_name(self):
        self.open_cash()
        customer = Customer.objects.create(full_name="Ana Registada", phone="841230000")
        sale = self.client.post("/api/sales/complete/", {**self.sale_payload(), "customer_id": str(customer.id)}, format="json")
        receipt = self.client.get(f"/api/sales/{sale.data['id']}/receipt/")
        self.assertEqual(receipt.data["customer"], "Ana Registada")

    def test_deleted_items_do_not_count_for_sale_total(self):
        self.open_cash()
        sale = Sale.objects.get(pk=self.client.post("/api/sales/complete/", self.sale_payload(), format="json").data["id"])
        self.client.delete(f"/api/sale-items/{sale.items.get().id}/")
        sale.refresh_from_db()
        self.assertEqual(sale.subtotal, Decimal("0.00"))

    def test_receipt_number_skips_numbers_already_used(self):
        self.open_cash()
        year = timezone.localdate().year
        Sale.objects.create(department="bar", receipt_number=f"OC-{year}-000001")
        sale = self.client.post("/api/sales/complete/", self.sale_payload(), format="json")
        self.assertEqual(sale.status_code, 201)
        self.assertEqual(sale.data["receipt_number"], f"OC-{year}-000002")

    def test_snapshot_with_closed_ids_keeps_other_sessions_and_never_reopens(self):
        mine = OperationalSession.objects.create(department="bar", label="Mesa 1")
        other = OperationalSession.objects.create(department="bar", label="Mesa 2", status="in_progress")
        paid = OperationalSession.objects.create(department="bar", label="Mesa 3", status="completed")
        response = self.client.post("/api/operational-sessions/snapshot/", {
            "department": "bar", "closed_ids": [str(mine.id), str(paid.id)],
            "sessions": [{"id": str(paid.id), "label": "Mesa 3", "status": "open", "items": []}],
        }, format="json")
        self.assertEqual(response.status_code, 200)
        for session in (mine, other, paid):
            session.refresh_from_db()
        self.assertEqual((mine.status, other.status, paid.status), ("cancelled", "in_progress", "completed"))
        self.assertEqual([row["id"] for row in response.data], [str(other.id)])
        listed = self.client.get("/api/operational-sessions/?department=bar&status=active")
        self.assertEqual([row["id"] for row in listed.data["results"]], [str(other.id)])

    def test_any_operator_can_read_business_settings_but_not_change_them(self):
        from settings_app.models import Settings
        config = Settings.objects.create(business_name="Loja")
        self.assertEqual(self.client.get("/api/settings/").status_code, 200)
        self.assertEqual(self.client.patch(f"/api/settings/{config.id}/", {"business_name": "X"}, format="json").status_code, 403)


class VipCardTests(APITestCase):
    """Cartão VIP: 3 cortes pagos no mês e os restantes desse mês free."""

    def setUp(self):
        self.user = User.objects.create_superuser(email="vip@test.local", password="1122")
        self.client.force_authenticate(self.user)
        self.customer = Customer.objects.create(full_name="Cliente VIP", phone="841234567")
        self.cut, self.punk, self.fade = (
            Service.objects.create(department="barbershop", category="Cortes", name=name, price=price)
            for name, price in (("Corte normal", 150), ("Punk", 150), ("Fade, low, mid ou taper", 200))
        )
        self.card = ensure_vip_card()
        self.client.post("/api/cash-sessions/open/", {"opening_amount": "0"}, format="json")

    def sell(self, *services, method="Dinheiro", customer=True):
        response = self.client.post("/api/sales/complete/", {
            "department": "barbershop", "customer_id": str(self.customer.id) if customer else None, "payment_method": method,
            "items": [{"service_id": str(service.id), "quantity": "1"} for service in services],
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return response.data

    def preview(self, *services):
        response = self.client.post("/api/promotions/preview/", {
            "customer_id": str(self.customer.id),
            "items": [{"service_id": str(service.id), "quantity": "1"} for service in services],
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return response.data[0]

    def test_default_card_covers_only_the_basic_cuts(self):
        self.assertEqual(self.card.threshold_count, 3)
        self.assertEqual({service.name for service in self.card.eligible_services.all()}, {"Corte normal", "Punk"})
        self.card.deleted_at = timezone.now()
        self.card.save()
        self.assertIsNone(ensure_vip_card())

    def test_three_paid_then_free_for_the_rest_of_the_month(self):
        totals = [self.sell(service)["total_amount"] for service in (self.cut, self.punk, self.cut)]
        self.assertEqual(totals, ["150.00"] * 3)
        self.assertEqual(self.preview(self.cut)["discount"], "150.00")
        for _ in range(4):
            sale = self.sell(self.cut)
            self.assertEqual(sale["total_amount"], "0.00")
            self.assertEqual(sale["offers"][0]["free_units"], 1)
        self.assertEqual(self.sell(self.fade)["total_amount"], "200.00")
        status_now = self.preview()
        self.assertEqual((status_now["paid"], status_now["free_used"]), (3, 4))

    def test_one_sale_can_hold_the_last_paid_cut_and_a_free_one(self):
        self.sell(self.cut, self.cut)
        sale = self.sell(self.cut, self.punk)
        self.assertEqual((sale["subtotal"], sale["total_amount"]), ("300.00", "150.00"))
        self.assertEqual(self.preview()["paid"], 3)

    def test_unpaid_credit_does_not_count_and_free_cut_is_not_a_debt(self):
        self.sell(self.cut, self.cut)
        debt = self.sell(self.cut, method="Crédito")
        self.assertEqual(self.preview(self.cut)["discount"], "0.00")
        self.client.post(f"/api/sales/{debt['id']}/receive-payment/", {"method": "cash"}, format="json")
        self.assertEqual(self.preview(self.cut)["discount"], "150.00")
        self.assertEqual(self.sell(self.cut, method="Crédito")["payment_status"], "paid")

    def test_count_restarts_next_month_and_without_customer_nothing_is_free(self):
        for _ in range(3):
            self.sell(self.cut)
        self.assertEqual(self.sell(self.cut, customer=False)["total_amount"], "150.00")
        first_of_month = timezone.localtime().replace(day=1, hour=0, minute=0)
        Sale.objects.update(receipt_issued_at=first_of_month - timedelta(minutes=1))
        self.assertEqual(self.preview()["paid"], 0)
        self.assertEqual(self.sell(self.cut)["total_amount"], "150.00")

    def test_card_is_configurable(self):
        response = self.client.patch(f"/api/promotions/{self.card.id}/", {
            "threshold_count": 1, "max_redemptions_per_period": 1, "eligible_service_ids": [str(self.fade.id)],
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual([self.sell(self.fade)["total_amount"] for _ in range(3)], ["200.00", "0.00", "200.00"])
        for payload in ({"threshold_count": 0}, {"eligible_service_ids": []}):
            self.assertEqual(self.client.patch(f"/api/promotions/{self.card.id}/", payload, format="json").status_code, 400)

    def test_cancelling_a_free_sale_returns_the_offer(self):
        for _ in range(3):
            self.sell(self.cut)
        sale = self.sell(self.cut)
        self.client.post(f"/api/sales/{sale['id']}/cancel/", {}, format="json")
        self.assertEqual(self.preview()["free_used"], 0)

    def open_account(self, department, label, items, **extra):
        return OperationalSession.objects.create(department=department, label=label, items=items, **extra)

    def test_bar_account_absorbs_the_chair_and_the_cut_still_counts(self):
        appointment = Appointment.objects.create(
            customer=self.customer, department="barbershop", service=self.cut, scheduled_for=timezone.now(), status="in_progress", price=150,
            employee=Employee.objects.create(user=self.user, department="barbershop", title="Barbeiro", hire_date="2026-01-01"),
        )
        cut = {"uid": "a", "service_id": str(self.cut.id), "label": "Corte normal", "price": 150, "quantity": 1}
        drink = {"uid": "b", "product_id": "x", "label": "Refrigerante", "price": 120, "quantity": 1}
        chair = self.open_account("barbershop", "Cadeira 1", [cut, drink], customer=self.customer, appointment=appointment, discount_amount=10)
        table = self.open_account("bar", "Mesa 1", [drink], client_name="Paulo")
        url = f"/api/operational-sessions/{table.id}/absorb/"
        response = self.client.post(url, {"source_id": str(chair.id)}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual([(item["label"], item["quantity"]) for item in response.data["items"]], [("Refrigerante", 2), ("Corte normal", 1)])
        self.assertEqual(response.data["discount_amount"], "10.00")
        self.assertEqual(response.data["client_name"], "Cliente VIP")
        chair.refresh_from_db()
        self.assertEqual(chair.status, OperationalSession.Status.CANCELLED)
        self.assertEqual(self.client.post(url, {"source_id": str(chair.id)}, format="json").status_code, 400)
        self.assertEqual(self.client.post(url, {"source_id": str(table.id)}, format="json").status_code, 400)

        def pay(account, department):
            return self.client.post("/api/sales/complete/", {
                "department": department, "operational_session_id": str(account.id), "payment_method": "Dinheiro",
                "items": [{"service_id": str(self.cut.id), "quantity": "1"}],
            }, format="json")

        self.assertEqual(pay(chair, "barbershop").status_code, 400)
        sale = pay(table, "bar")
        self.assertEqual(sale.status_code, 201)
        self.assertEqual(pay(table, "bar").status_code, 400)
        appointment.refresh_from_db()
        self.assertEqual(appointment.status, "completed")
        self.assertEqual(self.preview()["paid"], 1)

        def states(department, **params):
            result = self.client.get("/api/operational-sessions/history/", {"department": department, **params})
            self.assertEqual(result.status_code, status.HTTP_200_OK, result.data)
            return sorted(entry["state"] for entry in result.data["results"])

        self.assertEqual(states("barbershop"), ["merged", "paid"])
        self.assertEqual(states("bar"), ["paid"])
        self.open_account("bar", "Mesa 2", [drink])
        self.client.post(f"/api/sales/{sale.data['id']}/cancel/", {}, format="json")
        self.assertEqual(states("bar"), ["cancelled", "open"])
        self.assertEqual(states("bar", date_from="2020-01-01", date_to="2020-01-31"), ["open"])
        bad = self.client.get("/api/operational-sessions/history/", {"department": "bar", "date_from": "x"})
        self.assertEqual(bad.status_code, 400)
