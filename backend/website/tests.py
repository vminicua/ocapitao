from datetime import datetime, time, timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.hashers import make_password
from django.test import TestCase
from django.utils import timezone

from accounts.models import Employee, Role, User
from barbershop.models import Appointment, ScheduleBlock, Service
from customers.models import Customer
from pos.models import Payment, Sale, SaleItem
from settings_app.models import Settings

from .models import WebsiteLink, WebsitePassword
from .services import WebsiteError, build_snapshot, import_booking, synchronise, valid_base_url


class FakeClient:
    key = "chave"

    def __init__(self, bookings=(), fail_on=None):
        self.bookings, self.fail_on, self.calls = list(bookings), fail_on, []

    def call(self, method, path, payload=None):
        if path == self.fail_on:
            raise WebsiteError("Sem ligação ao site.")
        self.calls.append((path, payload))
        return {"marcacoes": self.bookings} if path == "pendentes" else {"ok": True}

    def sent(self, path):
        return [payload for name, payload in self.calls if name == path]


class WebsiteTests(TestCase):
    def setUp(self):
        Settings.objects.create(opening_time=time(8), closing_time=time(20), closed_weekdays=[], phone="840000000")
        self.roles = {code: Role.objects.create(code=code, name=code) for code in ("admin", "barber", "cashier")}
        self.ana = self.employee("Ana", "barber")
        self.beto = self.employee("Beto", "barber")
        self.service = Service.objects.create(
            department="barbershop", category="Cortes", name="Corte normal", duration_minutes=30, price="150.00"
        )
        day = timezone.localdate() + timedelta(days=2)
        self.start = timezone.make_aware(datetime.combine(day, time(10)))

    def employee(self, name, role, department="barbershop", **extra):
        user = User.objects.create_user(
            email=f"{name.lower()}@teste.local", password="8274", first_name=name, role=self.roles[role], **extra
        )
        return Employee.objects.create(user=user, department=department)

    def booking(self, **changes):
        return {
            "id": str(uuid4()), "nome": "Carlos Teste", "telefone": "+258841234567", "servico": str(self.service.pk),
            "barbeiro": str(self.ana.pk), "qualquer": False, "inicio": int(self.start.timestamp()), **changes,
        }

    def test_booking_enters_the_agenda_unconfirmed_and_only_once(self):
        data = self.booking()
        self.assertEqual(import_booking(data)["estado"], "recebida")
        self.assertEqual(import_booking(data)["estado"], "recebida")
        item = Appointment.objects.get()
        self.assertEqual((item.status, item.employee, item.scheduled_for), ("scheduled", self.ana, self.start))
        self.assertEqual((item.customer.phone, item.price), ("841234567", Decimal("150.00")))

    def test_booking_without_a_service_waits_for_the_shop_to_choose(self):
        data = self.booking(servico="")
        self.assertEqual(import_booking(data)["estado"], "recebida")
        item = Appointment.objects.get()
        self.assertEqual((item.service.name, item.price, item.duration_minutes), ("Serviço por escolher", 0, 30))
        self.assertFalse(item.service.active)
        self.assertIn("Escolha o serviço", item.notes)
        self.assertEqual([row["nome"] for row in build_snapshot()["servicos"]], ["Corte normal"])

    def test_deleted_booking_is_not_created_again(self):
        data = self.booking()
        import_booking(data)
        Appointment.objects.update(deleted_at=timezone.now())
        import_booking(data)
        self.assertEqual(Appointment.objects.count(), 1)

    def test_known_phone_reuses_the_customer_without_renaming(self):
        customer = Customer.objects.create(full_name="Carlos Antigo", phone="841234567")
        import_booking(self.booking())
        item = Appointment.objects.get()
        self.assertEqual(item.customer, customer)
        self.assertEqual(item.customer.full_name, "Carlos Antigo")
        self.assertIn("Carlos Teste", item.notes)

    def test_any_barber_moves_to_the_free_one(self):
        import_booking(self.booking())
        result = import_booking(self.booking(qualquer=True, telefone="842222222"))
        self.assertFalse(result["conflito"])
        self.assertEqual(Appointment.objects.filter(employee=self.beto).count(), 1)

    def test_conflict_is_kept_and_flagged(self):
        ScheduleBlock.objects.create(
            employee=self.ana, starts_at=self.start, ends_at=self.start + timedelta(hours=1), reason="Folga"
        )
        self.assertTrue(import_booking(self.booking())["conflito"])
        self.assertIn("ATENÇÃO", Appointment.objects.get().notes)

    def test_bad_data_is_refused(self):
        for changes in ({"servico": "x"}, {"inicio": "amanhã"}, {"nome": " "}, {"telefone": "12"}, {"servico": str(uuid4())}):
            self.assertEqual(import_booking(self.booking(**changes))["estado"], "recusada")
        self.assertFalse(Appointment.objects.exists())

    def test_snapshot_exposes_only_what_the_site_needs(self):
        self.employee("Caixa", "cashier")
        chefe = self.employee("Chefe", "admin", department="management")
        self.employee("Novo", "barber", force_password_change=True)
        import_booking(self.booking())
        snapshot = build_snapshot()
        self.assertEqual({item["nome"] for item in snapshot["barbeiros"]}, {"Ana", "Beto", "Novo"})
        # Sem password própria o administrador não entra; o caixa e quem ainda não mudou o PIN também não.
        self.assertEqual({item["nome"] for item in snapshot["contas"]}, {"Ana", "Beto"})
        self.assertNotIn("841234567", str(snapshot["marcacoes"]))
        self.assertEqual(snapshot["ocupado"][0]["inicio"], int(self.start.timestamp()))

        WebsitePassword.objects.create(user=chefe.user, password=make_password("uma frase comprida"))
        admin = next(item for item in build_snapshot()["contas"] if item["papel"] == "admin")
        self.assertNotEqual(admin["segredo"], chefe.user.password)
        User.objects.filter(pk=self.ana.user_id).update(is_active=False)
        self.assertNotIn("Ana", {item["nome"] for item in build_snapshot()["contas"]})

    def test_cancelled_booking_frees_the_slot(self):
        import_booking(self.booking())
        Appointment.objects.update(status="cancelled")
        self.assertEqual(build_snapshot()["ocupado"], [])

    def make_sale(self):
        sale = Sale.objects.create(
            department="barbershop", label="Atendimento Carlos", status="completed", total_amount="150", seller=self.ana
        )
        SaleItem.objects.create(sale=sale, item_type="service", description="Corte normal", unit_price="150")
        Payment.objects.create(sale=sale, method="mpesa", amount="150", paid_at=timezone.now())
        return sale

    def test_cycle_acknowledges_bookings_and_sends_only_changed_sales(self):
        sale = self.make_sale()
        link = WebsiteLink.objects.create(base_url="https://site.test")
        data = self.booking()
        client = FakeClient([data])
        synchronise(link, client)
        agenda = client.sent("agenda")[0]
        self.assertEqual(agenda["resultados"][0]["id"], data["id"])
        self.assertEqual(agenda["marcacoes"][0]["id"], data["id"])
        row = client.sent("vendas")[0]["vendas"][0]
        self.assertEqual((row["total"], row["pagamentos"]), ("150.00", {"mpesa": "150.00"}))
        self.assertNotIn("Carlos", str(row))

        link.refresh_from_db()
        Sale.objects.update(updated_at=timezone.now() - timedelta(hours=1))
        Payment.objects.update(updated_at=timezone.now() - timedelta(hours=1))
        SaleItem.objects.update(updated_at=timezone.now() - timedelta(hours=1))
        client = FakeClient()
        synchronise(link, client)
        self.assertEqual(client.sent("vendas"), [])
        sale.deleted_at = timezone.now()
        sale.save()
        client = FakeClient()
        synchronise(link, client)
        self.assertTrue(client.sent("vendas")[0]["vendas"][0]["apagada"])

    def test_failure_keeps_the_cursor_and_reports_the_error(self):
        self.make_sale()
        link = WebsiteLink.objects.create(base_url="https://site.test")
        with self.assertRaises(WebsiteError):
            synchronise(link, FakeClient(fail_on="vendas"))
        link.refresh_from_db()
        self.assertIsNone(link.sales_cursor)
        self.assertTrue(link.last_error)

    def test_one_broken_booking_does_not_stop_the_others(self):
        link = WebsiteLink.objects.create(base_url="https://site.test")
        good, bad = self.booking(), self.booking(telefone="843333333")
        real = import_booking
        with patch("website.services.import_booking", side_effect=lambda item: 1 / 0 if item is bad else real(item)):
            with self.assertLogs("website.services", "ERROR"):
                result = synchronise(link, FakeClient([bad, good]))
        self.assertEqual(result["marcacoes"], 1)

    def test_only_https_addresses(self):
        self.assertEqual(valid_base_url("site.test/"), "https://site.test")
        self.assertEqual(valid_base_url("http://127.0.0.1:8090"), "http://127.0.0.1:8090")
        for value in ("http://site.test", "", "ftp://site.test"):
            with self.assertRaises(WebsiteError):
                valid_base_url(value)
