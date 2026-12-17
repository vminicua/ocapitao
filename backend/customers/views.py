from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from barbershop.models import Service
from config.common.permissions import RoleBasedPermission
from config.common.viewsets import SoftDeleteModelViewSet

from .loyalty import card_statuses
from .models import Customer, LoyaltyLedger, LoyaltyProgram, Promotion, PromotionRedemption
from .serializers import CustomerSerializer, LoyaltyLedgerSerializer, LoyaltyProgramSerializer, PromotionPreviewSerializer, PromotionRedemptionSerializer, PromotionSerializer


class CustomerViewSet(SoftDeleteModelViewSet):
    queryset = Customer.objects.select_related("preferred_barber", "preferred_barber__user").all()
    serializer_class = CustomerSerializer
    permission_classes = [IsAuthenticated, RoleBasedPermission]
    allowed_permissions = {
        "list": ["customers.view", "customers.manage"], "retrieve": ["customers.view", "customers.manage"],
        "create": ["customers.manage"], "update": ["customers.manage"], "partial_update": ["customers.manage"],
        "destroy": ["customers.manage"],
    }


class LoyaltyManageViewSet(SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, RoleBasedPermission]
    allowed_permissions = {"list": ["loyalty.view", "promotions.view", "promotions.manage", "loyalty.adjust"], "retrieve": ["loyalty.view", "promotions.view", "promotions.manage", "loyalty.adjust"], "create": ["promotions.manage", "loyalty.adjust"], "update": ["promotions.manage", "loyalty.adjust"], "partial_update": ["promotions.manage", "loyalty.adjust"], "destroy": ["promotions.manage", "loyalty.adjust"]}


class LoyaltyProgramViewSet(LoyaltyManageViewSet):
    queryset = LoyaltyProgram.objects.all()
    serializer_class = LoyaltyProgramSerializer
    allowed_permissions = {"list": ["loyalty.view", "loyalty.adjust"], "retrieve": ["loyalty.view", "loyalty.adjust"], "create": ["loyalty.adjust"], "update": ["loyalty.adjust"], "partial_update": ["loyalty.adjust"], "destroy": ["loyalty.adjust"]}


class PromotionViewSet(LoyaltyManageViewSet):
    queryset = Promotion.objects.prefetch_related("eligible_services").all()
    serializer_class = PromotionSerializer
    allowed_permissions = {"list": ["loyalty.view", "promotions.view", "promotions.manage"], "retrieve": ["loyalty.view", "promotions.view", "promotions.manage"], "preview": ["pos.manage", "pos.view"], "create": ["promotions.manage"], "update": ["promotions.manage"], "partial_update": ["promotions.manage"], "destroy": ["promotions.manage"]}

    @action(detail=False, methods=["post"])
    def preview(self, request):
        """Situação do cliente no cartão e desconto que a conta vai ter ao ser paga."""
        serializer = PromotionPreviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        prices = dict(Service.objects.filter(pk__in=[item["service_id"] for item in data["items"]]).values_list("id", "price"))
        lines = [(item["service_id"], prices.get(item["service_id"], 0), item["quantity"]) for item in data["items"]]
        statuses = card_statuses(data["customer"], lines)
        # As promoções não se acumulam: só a melhor dá desconto.
        best = max(statuses, key=lambda status: status.discount, default=None)
        return Response([
            {
                "id": str(status.promotion.id),
                "name": status.promotion.name,
                "paid": status.paid,
                "threshold": status.promotion.threshold_count,
                "free_used": status.free_used,
                "free_limit": status.promotion.max_redemptions_per_period,
                "free_units": status.free_units if status is best else 0,
                "discount": str(status.discount if status is best else 0),
            }
            for status in statuses
        ])


class PromotionRedemptionViewSet(LoyaltyManageViewSet):
    queryset = PromotionRedemption.objects.select_related("promotion", "customer", "sale").all()
    serializer_class = PromotionRedemptionSerializer
    allowed_permissions = {"list": ["loyalty.view", "promotions.view", "promotions.manage"], "retrieve": ["loyalty.view", "promotions.view", "promotions.manage"], "create": ["loyalty.adjust"], "update": ["loyalty.adjust"], "partial_update": ["loyalty.adjust"], "destroy": ["loyalty.adjust"]}


class LoyaltyLedgerViewSet(LoyaltyManageViewSet):
    queryset = LoyaltyLedger.objects.select_related("customer", "sale").all()
    serializer_class = LoyaltyLedgerSerializer
    allowed_permissions = {"list": ["loyalty.view", "loyalty.adjust"], "retrieve": ["loyalty.view", "loyalty.adjust"], "create": ["loyalty.adjust"], "update": ["loyalty.adjust"], "partial_update": ["loyalty.adjust"], "destroy": ["loyalty.adjust"]}

# Create your views here.
