from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal, ROUND_DOWN

from django.db import models
from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from barbershop.models import Service

from .models import Customer, LoyaltyLedger, LoyaltyProgram, Promotion, PromotionRedemption


VIP_CARD_SERVICES = ("Corte normal", "Punk", "Escovinha")


@dataclass
class CardStatus:
    """Situação de um cliente numa promoção, com o que se aplica à conta atual."""

    promotion: Promotion
    paid: int
    free_used: int
    free_units: int
    discount: Decimal


def _month_bounds():
    start = timezone.localtime().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return start, (start.replace(day=28) + timedelta(days=4)).replace(day=1)


def card_statuses(customer, lines, exclude_sale=None):
    """Avalia as promoções ativas. `lines` são (id do serviço, preço, quantidade).

    Contam os serviços, não o balcão: um corte pago na conta do bar vale o mesmo.
    """
    from pos.models import Sale, SaleItem

    today = timezone.localdate()
    promotions = Promotion.objects.filter(active=True, deleted_at__isnull=True).filter(
        models.Q(starts_on__isnull=True) | models.Q(starts_on__lte=today),
        models.Q(ends_on__isnull=True) | models.Q(ends_on__gte=today),
    ).prefetch_related("eligible_services")
    start, end = _month_bounds()
    # A data do recibo é a da venda; a de criação muda quando a venda chega por sincronização.
    month_sales = Sale.objects.annotate(sold_at=Coalesce("receipt_issued_at", "created_at")).filter(
        customer=customer, status=Sale.Status.COMPLETED, deleted_at__isnull=True, sold_at__gte=start, sold_at__lt=end,
    )
    if exclude_sale:
        month_sales = month_sales.exclude(pk=exclude_sale.pk)
    result = []
    for promotion in promotions:
        eligible_ids = {service.id for service in promotion.eligible_services.all()}
        redemptions = promotion.redemptions.filter(sale__in=month_sales, reversed_at__isnull=True)
        free_used = redemptions.aggregate(total=Sum("free_units"))["total"] or 0
        # Só contam cortes realmente pagos: dívidas por cobrar e vendas a zero ficam de fora.
        paid_sales = month_sales.filter(payment_status=Sale.PaymentStatus.PAID, total_amount__gt=0)
        units = SaleItem.objects.filter(sale__in=paid_sales, service_id__in=eligible_ids, deleted_at__isnull=True)
        bought = units.aggregate(total=Sum("quantity"))["total"] or Decimal("0")
        free_in_paid = redemptions.filter(sale__in=paid_sales).aggregate(total=Sum("free_units"))["total"] or 0
        paid = max(0, int(bought) - free_in_paid)

        prices = sorted(
            (price for service_id, price, quantity in lines if service_id in eligible_ids for _ in range(int(quantity))),
            reverse=True,
        )
        # Na mesma conta, o cliente paga primeiro os serviços mais caros que lhe faltam.
        free_prices = prices[max(0, promotion.threshold_count - paid):]
        if promotion.max_redemptions_per_period:
            free_prices = free_prices[:max(0, promotion.max_redemptions_per_period - free_used)]
        value = sum(free_prices, Decimal("0"))
        if promotion.reward_type == Promotion.RewardType.PERCENTAGE:
            value = value * promotion.reward_value / Decimal("100")
        elif promotion.reward_type == Promotion.RewardType.FIXED:
            value = min(value, promotion.reward_value)
        result.append(CardStatus(promotion, paid, free_used, len(free_prices), value.quantize(Decimal("0.01"))))
    return result


def best_promotion_for_sale(sale):
    """Melhor promoção para a venda, ou None. As promoções não se acumulam."""
    if not sale.customer_id:
        return None
    lines = [
        (item.service_id, item.unit_price, item.quantity)
        for item in sale.items.filter(service__isnull=False, deleted_at__isnull=True)
    ]
    statuses = card_statuses(sale.customer, lines, exclude_sale=sale)
    best = max(statuses, key=lambda status: status.discount, default=None)
    return best if best and best.discount > 0 else None


def record_promotion(sale, status):
    if status:
        PromotionRedemption.objects.create(
            promotion=status.promotion, customer=sale.customer, sale=sale,
            discount_amount=status.discount, free_units=status.free_units,
        )


def ensure_vip_card():
    """Cria o Cartão VIP na primeira instalação. Nunca volta a criar um que tenha sido alterado ou apagado."""
    if Promotion.objects.exists():
        return None
    services = list(Service.objects.filter(
        department="barbershop", name__in=VIP_CARD_SERVICES, active=True, deleted_at__isnull=True,
    ))
    if not services:
        return None
    card = Promotion.objects.create(
        name="Cartão VIP",
        description="Paga 3 cortes no mês e os restantes desse mês são free.",
        department="barbershop",
        threshold_count=3,
    )
    card.eligible_services.set(services)
    return card


def accrue_points(sale):
    if not sale.customer_id or sale.payment_status != "paid" or sale.loyalty_entries.filter(entry_type=LoyaltyLedger.EntryType.EARN).exists():
        return
    program = LoyaltyProgram.objects.filter(active=True, deleted_at__isnull=True).first()
    if not program or program.points_per_currency <= 0:
        return
    customer = Customer.objects.select_for_update().get(pk=sale.customer_id)
    points = int((sale.total_amount * program.points_per_currency).to_integral_value(rounding=ROUND_DOWN))
    if points <= 0:
        return
    customer.loyalty_points += points
    customer.save(update_fields=["loyalty_points", "updated_at"])
    expires_at = timezone.now() + timedelta(days=program.points_expire_days) if program.points_expire_days else None
    LoyaltyLedger.objects.create(customer=customer, sale=sale, entry_type=LoyaltyLedger.EntryType.EARN, points=points, balance_after=customer.loyalty_points, expires_at=expires_at, notes="Pontos ganhos pela venda")


def reverse_loyalty_and_promotions(sale):
    for redemption in sale.promotion_redemptions.filter(reversed_at__isnull=True):
        redemption.reversed_at = timezone.now()
        redemption.save(update_fields=["reversed_at", "updated_at"])
    if not sale.customer_id:
        return
    earned = sale.loyalty_entries.filter(entry_type=LoyaltyLedger.EntryType.EARN).aggregate(total=Sum("points"))["total"] or 0
    if not earned or sale.loyalty_entries.filter(entry_type=LoyaltyLedger.EntryType.REVERSAL).exists():
        return
    customer = Customer.objects.select_for_update().get(pk=sale.customer_id)
    removed = min(customer.loyalty_points, earned)
    customer.loyalty_points -= removed
    customer.save(update_fields=["loyalty_points", "updated_at"])
    LoyaltyLedger.objects.create(customer=customer, sale=sale, entry_type=LoyaltyLedger.EntryType.REVERSAL, points=-removed, balance_after=customer.loyalty_points, notes="Estorno por cancelamento da venda")
