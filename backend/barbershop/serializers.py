from datetime import timedelta
from uuid import uuid4

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from accounts.models import Employee
from config.common.serializers import SyncableModelSerializer
from customers.models import Customer

from .models import Appointment, ScheduleBlock, Service, ServiceCategory
from .scheduling import ACTIVE_STATUSES, current_settings, slot_problem


class ServiceCategorySerializer(SyncableModelSerializer):
    parent_id = serializers.PrimaryKeyRelatedField(
        queryset=ServiceCategory.objects.all(),
        source="parent",
        allow_null=True,
        required=False,
    )
    parent_name = serializers.CharField(source="parent.name", read_only=True)
    child_count = serializers.SerializerMethodField()
    full_name = serializers.SerializerMethodField()

    class Meta:
        model = ServiceCategory
        fields = [
            "id",
            "remote_id",
            "sync_status",
            "deleted_at",
            "created_at",
            "updated_at",
            "department",
            "parent",
            "parent_id",
            "parent_name",
            "name",
            "description",
            "active",
            "child_count",
            "full_name",
        ]
        read_only_fields = ["parent"]

    def get_child_count(self, obj: ServiceCategory) -> int:
        return obj.children.filter(deleted_at__isnull=True).count()

    def get_full_name(self, obj: ServiceCategory) -> str:
        return str(obj)


class ServiceSerializer(SyncableModelSerializer):
    category_ref_id = serializers.PrimaryKeyRelatedField(
        queryset=ServiceCategory.objects.all(),
        source="category_ref",
        allow_null=True,
        required=False,
    )
    category_ref_name = serializers.CharField(source="category_ref.name", read_only=True)

    class Meta:
        model = Service
        fields = [
            "id",
            "remote_id",
            "sync_status",
            "deleted_at",
            "created_at",
            "updated_at",
            "department",
            "category",
            "subcategory",
            "category_ref",
            "category_ref_id",
            "category_ref_name",
            "name",
            "duration_minutes",
            "price",
            "active",
            "description",
        ]
        read_only_fields = ["category_ref"]
        extra_kwargs = {
            "category": {"required": False},
            "subcategory": {"required": False, "allow_blank": True},
        }

    def _apply_category_from_ref(self, attrs):
        category_ref = attrs.get("category_ref")
        if not category_ref:
            return attrs

        attrs["department"] = category_ref.department
        if category_ref.parent_id:
            attrs["category"] = category_ref.parent.name
            attrs["subcategory"] = category_ref.name
        else:
            attrs["category"] = category_ref.name
            attrs["subcategory"] = ""
        return attrs

    def validate(self, attrs):
        attrs = self._apply_category_from_ref(attrs)
        department = attrs.get("department") or getattr(self.instance, "department", None)
        category_ref = attrs.get("category_ref") or getattr(self.instance, "category_ref", None)
        category = attrs.get("category") or getattr(self.instance, "category", None)
        if not category:
            raise serializers.ValidationError({"category_ref_id": "Selecione a categoria ou subcategoria do serviço."})
        if category_ref and department and category_ref.department != department:
            raise serializers.ValidationError(
                {"category_ref_id": "A categoria do serviço não corresponde ao departamento selecionado."},
            )
        return attrs


Status = Appointment.Status
# "Em atendimento" só se atinge ao iniciar a marcação; com a conta aberta, só a cobrança a conclui.
STATUS_TRANSITIONS = {
    Status.SCHEDULED: {Status.CONFIRMED, Status.COMPLETED, Status.CANCELLED, Status.NO_SHOW},
    Status.CONFIRMED: {Status.SCHEDULED, Status.COMPLETED, Status.CANCELLED, Status.NO_SHOW},
    Status.IN_PROGRESS: {Status.SCHEDULED, Status.CANCELLED, Status.COMPLETED},
    Status.CANCELLED: {Status.SCHEDULED},
    Status.NO_SHOW: {Status.SCHEDULED},
    Status.COMPLETED: {Status.SCHEDULED},
}


class AppointmentSerializer(SyncableModelSerializer):
    customer_id = serializers.PrimaryKeyRelatedField(queryset=Customer.objects.filter(deleted_at__isnull=True), source="customer")
    employee_id = serializers.PrimaryKeyRelatedField(queryset=Employee.objects.filter(deleted_at__isnull=True), source="employee")
    service_id = serializers.PrimaryKeyRelatedField(queryset=Service.objects.filter(deleted_at__isnull=True), source="service")
    extra_service_ids = serializers.PrimaryKeyRelatedField(
        queryset=Service.objects.filter(deleted_at__isnull=True), source="extra_services", many=True, required=False
    )
    customer_name = serializers.CharField(source="customer.full_name", read_only=True)
    customer_phone = serializers.CharField(source="customer.phone", read_only=True)
    employee_name = serializers.SerializerMethodField()
    service_name = serializers.SerializerMethodField()
    ends_at = serializers.DateTimeField(read_only=True)
    repeat_weeks = serializers.IntegerField(write_only=True, required=False, min_value=0, max_value=26)
    outside_hours = serializers.BooleanField(write_only=True, required=False, default=False)

    class Meta:
        model = Appointment
        fields = [
            "id",
            "remote_id",
            "sync_status",
            "deleted_at",
            "created_at",
            "updated_at",
            "department",
            "customer",
            "customer_id",
            "customer_name",
            "customer_phone",
            "employee",
            "employee_id",
            "employee_name",
            "service",
            "service_id",
            "extra_service_ids",
            "service_name",
            "scheduled_for",
            "ends_at",
            "duration_minutes",
            "status",
            "walk_in",
            "payment_status",
            "price",
            "notes",
            "cancel_reason",
            "series_id",
            "repeat_weeks",
            "outside_hours",
        ]
        # O preço vem sempre do catálogo, tal como na cobrança.
        read_only_fields = ["customer", "employee", "service", "price", "payment_status", "series_id"]

    def get_employee_name(self, obj: Appointment) -> str:
        return obj.employee.user.get_full_name() or obj.employee.user.email

    def get_service_name(self, obj: Appointment) -> str:
        return " + ".join([obj.service.name, *(item.name for item in obj.extra_services.all())])

    @staticmethod
    def _open_sessions(instance):
        return instance.operational_sessions.filter(deleted_at__isnull=True).exclude(status__in=["completed", "cancelled"])

    def _value(self, attrs, name, default=None):
        return attrs.get(name, getattr(self.instance, name, default))

    def validate(self, attrs):
        self.outside_hours = attrs.pop("outside_hours", False)
        self.repeat_weeks = attrs.pop("repeat_weeks", 0)
        if self.instance and self.repeat_weeks:
            raise serializers.ValidationError({"repeat_weeks": "A repetição só pode ser definida ao criar a marcação."})

        walk_in = self._value(attrs, "walk_in", False)
        if walk_in and not current_settings().allow_walk_in:
            raise serializers.ValidationError({"walk_in": "Atendimentos sem marcação estão desativados nas configurações."})

        department, service = self._value(attrs, "department"), self._value(attrs, "service")
        if "extra_services" in attrs:
            attrs["extra_services"] = [item for item in dict.fromkeys(attrs["extra_services"]) if item != service]
            extras = attrs["extra_services"]
        else:
            extras = list(self.instance.extra_services.all()) if self.instance else []
        if any(item.department != department for item in [service, *extras]):
            raise serializers.ValidationError("O serviço escolhido não corresponde ao módulo selecionado.")
        services_changed = self.instance is None or "service" in attrs or "extra_services" in attrs
        if services_changed:
            known = set() if self.instance is None else {self.instance.service_id, *self.instance.extra_services.values_list("pk", flat=True)}
            if any(not item.active and item.pk not in known for item in [service, *extras]):
                raise serializers.ValidationError({"service_id": "O serviço escolhido já não está ativo."})
            attrs["price"] = sum(item.price for item in [service, *extras])
            if not attrs.get("duration_minutes"):
                attrs["duration_minutes"] = sum(item.duration_minutes for item in [service, *extras])
        duration = attrs.get("duration_minutes") or (self.instance.duration_minutes if self.instance else None) or service.duration_minutes

        target_status = self._value(attrs, "status", Status.SCHEDULED)
        if self.instance is None and target_status not in {Status.SCHEDULED, Status.CONFIRMED}:
            raise serializers.ValidationError({"status": "Uma marcação nova começa como agendada ou confirmada."})
        if self.instance and target_status != self.instance.status:
            if target_status not in STATUS_TRANSITIONS[self.instance.status]:
                raise serializers.ValidationError({"status": "Mudança de estado inválida para esta marcação."})
            if self.instance.status == Status.IN_PROGRESS and target_status == Status.COMPLETED and self._open_sessions(self.instance).exists():
                raise serializers.ValidationError({"status": "A conta deste atendimento ainda está aberta. A marcação fica concluída ao cobrar."})
            if self.instance.status == Status.COMPLETED and self.instance.sales.filter(status="completed", deleted_at__isnull=True).exists():
                raise serializers.ValidationError({"status": "Esta marcação já foi cobrada. Cancele primeiro a venda."})
            if target_status == Status.SCHEDULED:
                attrs.setdefault("cancel_reason", "")

        employee, scheduled_for = self._value(attrs, "employee"), self._value(attrs, "scheduled_for")
        changed = self.instance is None or any(
            name in attrs and attrs[name] != getattr(self.instance, name)
            for name in ("employee", "scheduled_for", "duration_minutes")
        )
        reactivated = self.instance is not None and self.instance.status not in ACTIVE_STATUSES
        if target_status not in ACTIVE_STATUSES or not (changed or reactivated):
            return attrs
        if self.instance is None and not employee.is_active_employee:
            raise serializers.ValidationError({"employee_id": "Este colaborador não está ativo."})

        moved = self.instance is None or scheduled_for != self.instance.scheduled_for
        if moved and not walk_in and scheduled_for < timezone.now() - timedelta(minutes=1):
            raise serializers.ValidationError({"scheduled_for": "A marcação não pode ser criada no passado."})
        problems = []
        for week in range(self.repeat_weeks + 1):
            start = scheduled_for + timedelta(weeks=week)
            problem = slot_problem(
                employee, start, start + timedelta(minutes=duration),
                exclude_id=self.instance.pk if self.instance else None, outside_hours=self.outside_hours or walk_in,
            )
            if problem:
                label = timezone.localtime(start).strftime("%d/%m")
                problems.append(f"{label}: {problem}" if self.repeat_weeks else problem)
        if problems:
            raise serializers.ValidationError({"scheduled_for": problems})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        if not self.repeat_weeks:
            return super().create(validated_data)
        extras = validated_data.pop("extra_services", [])
        series, first = uuid4(), None
        for week in range(self.repeat_weeks + 1):
            data = {**validated_data, "series_id": series, "scheduled_for": validated_data["scheduled_for"] + timedelta(weeks=week)}
            if week:
                data.pop("id", None)
                data["status"] = Status.SCHEDULED
            item = Appointment.objects.create(**data)
            item.extra_services.set(extras)
            first = first or item
        return first

    @transaction.atomic
    def update(self, instance, validated_data):
        previous = instance.status
        instance = super().update(instance, validated_data)
        if previous == Status.IN_PROGRESS and instance.status != previous:
            # Deixou de haver atendimento: a conta aberta na cadeira também é fechada.
            for session in self._open_sessions(instance):
                session.status = "cancelled"
                session.save(update_fields=["status", "updated_at"])
        return instance


class ScheduleBlockSerializer(SyncableModelSerializer):
    employee_id = serializers.PrimaryKeyRelatedField(
        queryset=Employee.objects.filter(deleted_at__isnull=True), source="employee", allow_null=True, required=False
    )
    employee_name = serializers.SerializerMethodField()

    class Meta:
        model = ScheduleBlock
        fields = [
            "id", "remote_id", "sync_status", "deleted_at", "created_at", "updated_at",
            "employee", "employee_id", "employee_name", "starts_at", "ends_at", "repeats_weekly", "repeat_until", "reason",
        ]
        read_only_fields = ["employee"]

    def get_employee_name(self, obj: ScheduleBlock) -> str:
        return (obj.employee.user.get_full_name() or obj.employee.user.email) if obj.employee_id else "Toda a casa"

    def validate(self, attrs):
        start = attrs.get("starts_at") or self.instance.starts_at
        end = attrs.get("ends_at") or self.instance.ends_at
        if end <= start:
            raise serializers.ValidationError({"ends_at": "O fim tem de ser depois do início."})
        if attrs.get("repeats_weekly", getattr(self.instance, "repeats_weekly", False)) and end - start > timedelta(days=7):
            raise serializers.ValidationError({"ends_at": "Um bloqueio semanal não pode durar mais de 7 dias."})
        return attrs
