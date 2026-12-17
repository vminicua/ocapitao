from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import Employee, Permission, Role, User
from customers.models import Customer
from django.utils import timezone
from datetime import datetime, time, timedelta
from io import StringIO
from django.core.management import call_command
from pos.models import OperationalSession
from settings_app.models import Settings

from .menu import OFFICIAL_MENU
from .models import Appointment, ScheduleBlock, Service, ServiceCategory


class ServiceCatalogTests(APITestCase):
    def setUp(self):
        manage_permission = Permission.objects.create(
            module="settings",
            code="settings.manage",
            name="Gerir configurações",
        )
        view_permission = Permission.objects.create(
            module="settings",
            code="settings.view",
            name="Consultar configurações",
        )
        self.manager_role = Role.objects.create(code="settings-manager", name="Settings Manager")
        self.manager_role.permissions.set([manage_permission, view_permission])
        self.viewer_role = Role.objects.create(code="settings-viewer", name="Settings Viewer")
        self.viewer_role.permissions.set([view_permission])

        self.manager = User.objects.create_user(
            email="settings@ocapitao.local",
            password="1122",
            first_name="Settings",
            role=self.manager_role,
        )
        self.viewer = User.objects.create_user(
            email="viewer@ocapitao.local",
            password="1122",
            first_name="Viewer",
            role=self.viewer_role,
        )

    def test_settings_manager_can_create_service_category_and_service(self):
        self.client.force_authenticate(self.manager)

        root_response = self.client.post(
            "/api/service-categories/",
            {
                "department": ServiceCategory.Department.BARBERSHOP,
                "name": "Cortes",
                "description": "Categorias principais",
                "active": True,
            },
            format="json",
        )
        self.assertEqual(root_response.status_code, status.HTTP_201_CREATED)

        subcategory_response = self.client.post(
            "/api/service-categories/",
            {
                "department": ServiceCategory.Department.BARBERSHOP,
                "parent_id": root_response.data["id"],
                "name": "Clássico",
                "description": "Cortes de rotina",
                "active": True,
            },
            format="json",
        )
        self.assertEqual(subcategory_response.status_code, status.HTTP_201_CREATED)

        service_response = self.client.post(
            "/api/services/",
            {
                "department": Service.Department.CARWASH,
                "category_ref_id": subcategory_response.data["id"],
                "name": "Corte normal",
                "duration_minutes": 35,
                "price": "250.00",
                "active": True,
                "description": "Serviço padrão",
            },
            format="json",
        )

        self.assertEqual(service_response.status_code, status.HTTP_201_CREATED)
        service = Service.objects.get(pk=service_response.data["id"])
        self.assertEqual(service.department, Service.Department.BARBERSHOP)
        self.assertEqual(service.category, "Cortes")
        self.assertEqual(service.subcategory, "Clássico")

    def test_settings_viewer_can_list_service_categories_but_cannot_create(self):
        ServiceCategory.objects.create(
            department=ServiceCategory.Department.CARWASH,
            name="Lavagens",
            description="Estrutura do carwash",
        )
        self.client.force_authenticate(self.viewer)

        list_response = self.client.get("/api/service-categories/")
        create_response = self.client.post(
            "/api/service-categories/",
            {
                "department": ServiceCategory.Department.CARWASH,
                "name": "Premium",
                "active": True,
            },
            format="json",
        )

        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(create_response.status_code, status.HTTP_403_FORBIDDEN)


class AppointmentOperationsTests(APITestCase):
    def setUp(self):
        role = Role.objects.create(code="admin", name="Administrador Agenda")
        role.permissions.add(Permission.objects.get(code="appointments.manage"))
        self.user = User.objects.create_user(email="agenda@test.local", password="1122", role=role)
        self.employee = Employee.objects.create(user=self.user, department=Employee.Department.BARBERSHOP)
        self.customer = Customer.objects.create(full_name="Ana Agenda", phone="841234567")
        category = ServiceCategory.objects.create(department="barbershop", name="Cortes")
        self.service = Service.objects.create(
            department="barbershop", category="Cortes", category_ref=category,
            name="Corte", duration_minutes=30, price="300.00",
        )
        self.client.force_authenticate(self.user)

    @staticmethod
    def ten_am(days=1):
        return timezone.make_aware(datetime.combine(timezone.localdate() + timedelta(days=days), time(10)))

    def payload(self, minutes=60):
        return {
            "department": "barbershop", "customer_id": str(self.customer.id),
            "employee_id": str(self.employee.id), "service_id": str(self.service.id),
            "scheduled_for": (self.ten_am() + timedelta(minutes=minutes)).isoformat(),
            "price": "300.00", "status": "scheduled", "payment_status": "pending",
        }

    def test_conflicting_appointment_is_rejected(self):
        first = self.client.post("/api/appointments/", self.payload(), format="json")
        second = self.client.post("/api/appointments/", self.payload(minutes=70), format="json")
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_400_BAD_REQUEST)

    def test_start_appointment_creates_linked_operational_session(self):
        created = self.client.post("/api/appointments/", self.payload(), format="json")
        response = self.client.post(f"/api/appointments/{created.data['id']}/start/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        appointment = Appointment.objects.get(pk=created.data["id"])
        session = OperationalSession.objects.get(appointment=appointment)
        self.assertEqual(appointment.status, Appointment.Status.IN_PROGRESS)
        self.assertEqual(session.responsible, self.employee)
        self.assertEqual(session.items[0]["service_id"], str(self.service.id))

    def test_back_to_back_is_allowed_but_overlap_with_longer_service_is_not(self):
        long_service = Service.objects.create(
            department="barbershop", category="Cortes", category_ref=self.service.category_ref,
            name="Longo", duration_minutes=60, price="500.00",
        )
        start = self.ten_am()
        first = {**self.payload(), "service_id": str(long_service.id), "scheduled_for": start.isoformat()}
        self.assertEqual(self.client.post("/api/appointments/", first, format="json").status_code, 201)
        overlap = {**self.payload(), "scheduled_for": (start + timedelta(minutes=45)).isoformat()}
        self.assertEqual(self.client.post("/api/appointments/", overlap, format="json").status_code, 400)
        after = {**self.payload(), "scheduled_for": (start + timedelta(minutes=60)).isoformat()}
        self.assertEqual(self.client.post("/api/appointments/", after, format="json").status_code, 201)

    def test_past_appointment_can_still_be_updated(self):
        appointment = Appointment.objects.create(
            department="barbershop", customer=self.customer, employee=self.employee, service=self.service,
            scheduled_for=timezone.now() - timedelta(minutes=10), price="300.00",
        )
        response = self.client.patch(f"/api/appointments/{appointment.id}/", {"notes": "Atrasado"}, format="json")
        self.assertEqual(response.status_code, 200)

    def book(self, start, **extra):
        return self.client.post("/api/appointments/", {**self.payload(), "scheduled_for": start.isoformat(), **extra}, format="json")

    def slots(self, day, **params):
        response = self.client.get("/api/appointments/availability/", {"date": day.isoformat(), **params})
        self.assertEqual(response.status_code, 200, response.data)
        return [timezone.localtime(datetime.fromisoformat(item["start"])).strftime("%H:%M") for item in response.data["slots"]]

    def test_extra_services_add_up_and_reach_the_bill(self):
        beard = Service.objects.create(department="barbershop", category="Barba", name="Barba", duration_minutes=20, price="100.00")
        created = self.book(self.ten_am(), extra_service_ids=[str(beard.id), str(self.service.id)], price="1.00")
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual((created.data["price"], created.data["duration_minutes"]), ("400.00", 50))
        self.assertEqual(created.data["service_name"], "Corte + Barba")
        self.client.post(f"/api/appointments/{created.data['id']}/start/", {}, format="json")
        self.assertEqual([item["label"] for item in OperationalSession.objects.get().items], ["Corte", "Barba"])

    def test_opening_hours_closed_days_and_override(self):
        day = self.ten_am()
        Settings.objects.all().delete()
        config = Settings.objects.create(opening_time=time(9), closing_time=time(18), closed_weekdays=[])
        self.assertEqual(self.book(day.replace(hour=8)).status_code, 400)
        self.assertEqual(self.book(day.replace(hour=17, minute=45)).status_code, 400)
        self.assertEqual(self.book(day.replace(hour=8), outside_hours=True).status_code, 201)
        config.closed_weekdays = [timezone.localtime(day).weekday()]
        config.save()
        self.assertEqual(self.book(day).status_code, 400)
        self.assertEqual(self.slots(day.date()), [])

    def test_weekly_block_stops_booking_and_hides_slots(self):
        lunch = self.ten_am(days=1).replace(hour=12)
        response = self.client.post("/api/schedule-blocks/", {
            "employee_id": str(self.employee.id), "starts_at": lunch.isoformat(),
            "ends_at": (lunch + timedelta(hours=1)).isoformat(), "repeats_weekly": True, "reason": "Almoço",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        next_week = lunch + timedelta(weeks=2)
        self.assertEqual(self.book(next_week + timedelta(minutes=30)).status_code, 400)
        free = self.slots(next_week.date())
        self.assertIn("11:30", free)
        self.assertNotIn("12:00", free)
        self.assertNotIn("12:30", free)
        self.assertIn("13:00", free)
        self.assertIn("12:00", self.slots((next_week + timedelta(days=1)).date()))
        ScheduleBlock.objects.update(repeat_until=lunch.date())
        self.assertEqual(self.book(next_week).status_code, 201)

    def test_slots_respect_duration_and_existing_bookings(self):
        day = self.ten_am()
        self.assertEqual(self.book(day).status_code, 201)
        free = self.slots(day.date(), duration=60)
        self.assertNotIn("09:30", free)
        self.assertNotIn("10:00", free)
        self.assertIn("09:00", free)
        self.assertIn("10:30", free)

    def test_weekly_series_is_all_or_nothing_and_can_be_cancelled(self):
        day = self.ten_am()
        self.assertEqual(self.book(day + timedelta(weeks=2)).status_code, 201)
        self.assertEqual(self.book(day, repeat_weeks=3).status_code, 400)
        self.assertEqual(Appointment.objects.count(), 1)
        created = self.book(day + timedelta(hours=1), repeat_weeks=3)
        self.assertEqual(created.status_code, 201, created.data)
        series = Appointment.objects.filter(series_id=created.data["series_id"]).order_by("scheduled_for")
        self.assertEqual(series.count(), 4)
        response = self.client.post(f"/api/appointments/{series[1].id}/cancel-series/", {"reason": "Viagem"}, format="json")
        self.assertEqual(response.data["cancelled"], 3)
        self.assertEqual(series.filter(status="cancelled").count(), 3)

    def test_status_flow_closes_the_open_bill(self):
        item = self.book(self.ten_am()).data
        url = f"/api/appointments/{item['id']}/"
        self.assertEqual(self.client.patch(url, {"status": "in_progress"}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {"status": "confirmed"}, format="json").status_code, 200)
        self.assertEqual(self.client.post(f"{url}start/", {}, format="json").status_code, 200)
        self.assertEqual(self.client.patch(url, {"status": "completed"}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {"status": "cancelled", "cancel_reason": "Desistiu"}, format="json").status_code, 200)
        self.assertEqual(OperationalSession.objects.get().status, "cancelled")
        # O horário ficou livre; a marcação cancelada só volta se ele continuar livre.
        self.assertEqual(self.book(self.ten_am()).status_code, 201)
        self.assertEqual(self.client.patch(url, {"status": "scheduled"}, format="json").status_code, 400)

    def test_invalid_availability_date(self):
        self.assertEqual(self.client.get("/api/appointments/availability/", {"date": "2026-99-01"}).status_code, 400)


class OfficialMenuTests(APITestCase):
    def test_menu_updates_prices_and_retires_other_services(self):
        cut = Service.objects.create(department="barbershop", category="Cortes", name="Corte normal", price="350", duration_minutes=25)
        old = Service.objects.create(department="barbershop", category="Cortes", name="Skin fade", price="500")
        wash = Service.objects.create(department="carwash", category="Lavagens", name="Lavagem simples", price="450")
        call_command("aplicar_menu", verbosity=0, stdout=StringIO())
        call_command("aplicar_menu", verbosity=0, stdout=StringIO())
        for item in (cut, old, wash):
            item.refresh_from_db()
        self.assertEqual((cut.price, cut.duration_minutes), (150, 25))
        self.assertEqual((old.active, wash.active), (False, True))
        self.assertEqual(Service.objects.filter(department="barbershop", active=True).count(), len(OFFICIAL_MENU))


class BookableTeamTests(APITestCase):
    def test_cashier_is_not_bookable_even_inside_the_barbershop(self):
        from accounts.models import Role
        from .scheduling import bookable_employees

        for code in ("barber", "cashier"):
            role = Role.objects.create(code=code, name=code)
            user = User.objects.create_user(email=f"{code}@team.local", password="1122", role=role)
            Employee.objects.create(user=user, department="barbershop", title="Operador", hire_date="2026-01-01")
        self.assertEqual([item.user.email for item in bookable_employees("barbershop")], ["barber@team.local"])
