from rest_framework import serializers

from accounts.models import Employee
from barbershop.models import Service
from config.common.serializers import SyncableModelSerializer

from .models import Customer, LoyaltyLedger, LoyaltyProgram, Promotion, PromotionRedemption


class CustomerSerializer(SyncableModelSerializer):
    preferred_barber_id = serializers.PrimaryKeyRelatedField(
        queryset=Employee.objects.all(),
        source="preferred_barber",
        write_only=True,
        allow_null=True,
        required=False,
    )
    preferred_barber_name = serializers.CharField(source="preferred_barber.user.get_full_name", read_only=True)

    class Meta:
        model = Customer
        fields = [
            "id",
            "remote_id",
            "sync_status",
            "deleted_at",
            "created_at",
            "updated_at",
            "full_name",
            "phone",
            "email",
            "address",
            "birth_date",
            "preferred_barber",
            "preferred_barber_id",
            "preferred_barber_name",
            "loyalty_points",
            "notes",
            "active",
        ]
        read_only_fields = ["preferred_barber"]

    def validate_phone(self, value):
        normalized = "".join(character for character in value if character.isdigit() or character == "+")
        if len(normalized.lstrip("+")) < 8:
            raise serializers.ValidationError("Introduza um número de telefone válido.")
        duplicate = Customer.objects.filter(phone=normalized, deleted_at__isnull=True)
        if self.instance:
            duplicate = duplicate.exclude(pk=self.instance.pk)
        if duplicate.exists():
            raise serializers.ValidationError("Já existe um cliente com este telefone.")
        return normalized

    def validate_email(self, value):
        if not value:
            return value
        duplicate = Customer.objects.filter(email__iexact=value, deleted_at__isnull=True)
        if self.instance:
            duplicate = duplicate.exclude(pk=self.instance.pk)
        if duplicate.exists():
            raise serializers.ValidationError("Já existe um cliente com este email.")
        return value.lower()


class LoyaltyProgramSerializer(SyncableModelSerializer):
    class Meta:
        model = LoyaltyProgram
        fields = "__all__"


class PromotionSerializer(SyncableModelSerializer):
    eligible_service_ids = serializers.PrimaryKeyRelatedField(many=True, queryset=Service.objects.all(), source="eligible_services", write_only=True, required=False)
    eligible_services = serializers.SerializerMethodField()
    class Meta:
        model = Promotion
        fields = "__all__"

    def get_eligible_services(self, obj):
        return [{"id": str(service.id), "name": service.name} for service in obj.eligible_services.all()]

    def validate_threshold_count(self, value):
        if value < 1:
            raise serializers.ValidationError("Indique pelo menos 1 serviço pago.")
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)

        def current(name):
            return attrs.get(name, getattr(self.instance, name, None) if self.instance else None)

        if "eligible_services" in attrs:
            department = current("department")
            if not attrs["eligible_services"]:
                raise serializers.ValidationError({"eligible_service_ids": "Escolha pelo menos um serviço aplicável."})
            if any(service.department != department for service in attrs["eligible_services"]):
                raise serializers.ValidationError({"eligible_service_ids": "Os serviços têm de ser do mesmo departamento."})
        if current("starts_on") and current("ends_on") and current("ends_on") < current("starts_on"):
            raise serializers.ValidationError({"ends_on": "A data final não pode ser anterior à inicial."})
        return attrs


class PromotionPreviewItemSerializer(serializers.Serializer):
    service_id = serializers.UUIDField()
    quantity = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)


class PromotionPreviewSerializer(serializers.Serializer):
    customer_id = serializers.PrimaryKeyRelatedField(queryset=Customer.objects.filter(deleted_at__isnull=True), source="customer")
    items = PromotionPreviewItemSerializer(many=True, allow_empty=True)


class PromotionRedemptionSerializer(SyncableModelSerializer):
    promotion_name = serializers.CharField(source="promotion.name", read_only=True)
    customer_name = serializers.CharField(source="customer.full_name", read_only=True)
    class Meta:
        model = PromotionRedemption
        fields = "__all__"


class LoyaltyLedgerSerializer(SyncableModelSerializer):
    customer_name = serializers.CharField(source="customer.full_name", read_only=True)
    class Meta:
        model = LoyaltyLedger
        fields = "__all__"
