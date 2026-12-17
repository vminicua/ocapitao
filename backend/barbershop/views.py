from datetime import time, timedelta

from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import action
from rest_framework.response import Response
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.exceptions import ValidationError

from config.common.permissions import RoleBasedPermission
from config.common.viewsets import SoftDeleteModelViewSet

from .models import Appointment, ScheduleBlock, Service, ServiceCategory
from .scheduling import blocks_between, bookable_employees, free_slots, local_datetime, opening_window
from .serializers import AppointmentSerializer, ScheduleBlockSerializer, ServiceCategorySerializer, ServiceSerializer


class ServiceCategoryViewSet(SoftDeleteModelViewSet):
    queryset = ServiceCategory.objects.select_related("parent").all()
    serializer_class = ServiceCategorySerializer
    permission_classes = [IsAuthenticated, RoleBasedPermission]
    allowed_permissions = {
        "list": [
            "barbershop.view",
            "barbershop.manage",
            "carwash.view",
            "carwash.manage",
            "pos.view",
            "pos.manage",
            "appointments.view",
            "appointments.manage",
            "settings.view",
            "settings.manage",
        ],
        "retrieve": [
            "barbershop.view",
            "barbershop.manage",
            "carwash.view",
            "carwash.manage",
            "pos.view",
            "pos.manage",
            "appointments.view",
            "appointments.manage",
            "settings.view",
            "settings.manage",
        ],
        "create": ["settings.manage"],
        "update": ["settings.manage"],
        "partial_update": ["settings.manage"],
        "destroy": ["settings.manage"],
    }

    def get_queryset(self):
        queryset = super().get_queryset()
        department = self.request.query_params.get("department")
        if department:
            queryset = queryset.filter(department=department)
        parent = self.request.query_params.get("parent")
        if parent == "root":
            queryset = queryset.filter(parent__isnull=True)
        elif parent:
            queryset = queryset.filter(parent_id=parent)
        active = self.request.query_params.get("active")
        if active in {"true", "false"}:
            queryset = queryset.filter(active=active == "true")
        return queryset


class ServiceViewSet(SoftDeleteModelViewSet):
    queryset = Service.objects.select_related("category_ref", "category_ref__parent").all()
    serializer_class = ServiceSerializer
    permission_classes = [IsAuthenticated, RoleBasedPermission]
    allowed_permissions = {
        "list": [
            "barbershop.view",
            "barbershop.manage",
            "carwash.view",
            "carwash.manage",
            "pos.view",
            "pos.manage",
            "appointments.view",
            "appointments.manage",
            "settings.view",
            "settings.manage",
        ],
        "retrieve": [
            "barbershop.view",
            "barbershop.manage",
            "carwash.view",
            "carwash.manage",
            "pos.view",
            "pos.manage",
            "appointments.view",
            "appointments.manage",
            "settings.view",
            "settings.manage",
        ],
        "create": ["settings.manage"],
        "update": ["settings.manage"],
        "partial_update": ["settings.manage"],
        "destroy": ["settings.manage"],
    }

    def get_queryset(self):
        queryset = super().get_queryset()
        department = self.request.query_params.get("department")
        if department:
            queryset = queryset.filter(department=department)
        category_ref = self.request.query_params.get("category_ref")
        if category_ref:
            queryset = queryset.filter(category_ref_id=category_ref)
        active = self.request.query_params.get("active")
        if active in {"true", "false"}:
            queryset = queryset.filter(active=active == "true")
        return queryset


class AppointmentViewSet(SoftDeleteModelViewSet):
    queryset = Appointment.objects.select_related("customer", "employee__user", "service").prefetch_related("extra_services")
    serializer_class = AppointmentSerializer
    permission_classes = [IsAuthenticated, RoleBasedPermission]
    allowed_permissions = {
        "list": ["appointments.view", "appointments.manage"], "retrieve": ["appointments.view", "appointments.manage"],
        "create": ["appointments.manage"], "update": ["appointments.manage"], "partial_update": ["appointments.manage"],
        "destroy": ["appointments.manage"], "start": ["appointments.manage"],
        "availability": ["appointments.view", "appointments.manage"], "cancel_series": ["appointments.manage"],
    }

    def get_queryset(self):
        queryset = super().get_queryset()
        department = self.request.query_params.get("department")
        if department:
            queryset = queryset.filter(department=department)
        status = self.request.query_params.get("status")
        if status:
            queryset = queryset.filter(status=status)
        for name, lookup in (("date_from", "scheduled_for__date__gte"), ("date_to", "scheduled_for__date__lte")):
            value = self.request.query_params.get(name)
            if value:
                queryset = queryset.filter(**{lookup: self._parse_day(value)})
        return queryset

    @staticmethod
    def _parse_day(value):
        try:
            day = parse_date(value or "")
        except ValueError:
            day = None
        if day is None:
            raise ValidationError("Data inválida. Use o formato AAAA-MM-DD.")
        return day

    @action(detail=False, methods=["get"])
    def availability(self, request):
        """Horários livres de um dia e bloqueios de cada colaborador."""
        params = request.query_params
        day = self._parse_day(params.get("date"))
        employees = bookable_employees(params.get("department") or Appointment.Department.BARBERSHOP)
        if params.get("employee_id"):
            from accounts.models import Employee
            employees = list(Employee.objects.filter(pk=params["employee_id"], is_active_employee=True, deleted_at__isnull=True))
        try:
            duration = int(params.get("duration") or 30)
        except ValueError:
            raise ValidationError({"duration": "Duração inválida."}) from None
        window = opening_window(day)
        day_start = local_datetime(day, time.min)
        day_end = day_start + timedelta(days=1)
        ids = list(Appointment.objects.filter(scheduled_for__date=day).values_list("employee_id", flat=True))
        return Response({
            "date": day.isoformat(),
            "closed": window is None,
            "opens_at": window[0].isoformat() if window else None,
            "closes_at": window[1].isoformat() if window else None,
            "slots": free_slots(day, employees, duration, params.get("exclude") or None),
            "blocks": [
                {"id": str(block.pk), "employee_id": str(block.employee_id) if block.employee_id else None,
                 "reason": block.reason, "starts_at": max(period[0], day_start).isoformat(), "ends_at": min(period[1], day_end).isoformat()}
                for block, period in blocks_between({*ids, *(item.pk for item in bookable_employees("barbershop")), *(item.pk for item in bookable_employees("carwash"))}, day_start, day_end)
            ],
        })

    @action(detail=True, methods=["post"], url_path="cancel-series")
    def cancel_series(self, request, pk=None):
        """Cancela esta marcação e as seguintes da mesma série."""
        appointment = self.get_object()
        if not appointment.series_id:
            raise ValidationError("Esta marcação não pertence a uma série.")
        reason = str((request.data or {}).get("reason") or "")[:200]
        with transaction.atomic():
            items = Appointment.objects.filter(
                series_id=appointment.series_id, scheduled_for__gte=appointment.scheduled_for, deleted_at__isnull=True,
                status__in=[Appointment.Status.SCHEDULED, Appointment.Status.CONFIRMED],
            )
            cancelled = 0
            for item in items:
                item.status, item.cancel_reason = Appointment.Status.CANCELLED, reason
                item.save(update_fields=["status", "cancel_reason", "updated_at"])
                cancelled += 1
        return Response({"cancelled": cancelled})

    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        with transaction.atomic():
            appointment = self.get_object()
            if appointment.status not in (Appointment.Status.SCHEDULED, Appointment.Status.CONFIRMED):
                raise ValidationError("Apenas marcações agendadas podem ser iniciadas.")
            services = [appointment.service, *appointment.extra_services.all()]
            appointment.status = Appointment.Status.IN_PROGRESS
            # A cobrança usa o preço atual do catálogo; a marcação acompanha-o.
            appointment.price = sum(item.price for item in services)
            appointment.save(update_fields=["status", "price", "updated_at"])
            from pos.models import OperationalSession
            session = OperationalSession.objects.create(
                department=appointment.department,
                label=f"Atendimento {appointment.customer.full_name}",
                customer=appointment.customer,
                responsible=appointment.employee,
                appointment=appointment,
                client_name=appointment.customer.full_name,
                phone=appointment.customer.phone,
                status=OperationalSession.Status.IN_PROGRESS,
                started_at=timezone.now(),
                created_by=request.user,
                items=[{
                    "uid": f"appointment-{appointment.id}-{index}", "service_id": str(item.pk),
                    "label": item.name, "price": float(item.price), "kind": "service",
                    "department": appointment.department, "has_stock": False, "quantity": 1,
                } for index, item in enumerate(services)],
            )
        return Response({"appointment": self.get_serializer(appointment).data, "operational_session_id": str(session.id)})


class ScheduleBlockViewSet(SoftDeleteModelViewSet):
    queryset = ScheduleBlock.objects.select_related("employee__user").all()
    serializer_class = ScheduleBlockSerializer
    permission_classes = [IsAuthenticated, RoleBasedPermission]
    allowed_permissions = {
        "list": ["appointments.view", "appointments.manage"], "retrieve": ["appointments.view", "appointments.manage"],
        "create": ["appointments.manage"], "update": ["appointments.manage"], "partial_update": ["appointments.manage"],
        "destroy": ["appointments.manage"],
    }
