"""Histórico de contas de um departamento: abertas, pagas, em dívida, canceladas e juntas."""

from django.db.models import Q
from django.db.models.functions import Coalesce

from .models import OperationalSession, Sale

HISTORY_LIMIT = 500
CLOSED_STATUSES = [OperationalSession.Status.COMPLETED, OperationalSession.Status.CANCELLED]


def person(employee):
    return (employee.user.get_full_name() or employee.user.email) if employee else ""


def sale_entry(sale):
    if sale.status == Sale.Status.CANCELLED:
        state = "cancelled"
    else:
        state = "debt" if sale.balance_due > 0 else "paid"
    return {
        "id": str(sale.id), "state": state, "department": sale.department, "label": sale.label,
        "customer": sale.customer.full_name if sale.customer else sale.customer_name,
        "phone": sale.customer.phone if sale.customer else "",
        "responsible": person(sale.seller), "at": sale.sold_at, "receipt_number": sale.receipt_number or "",
        "items": [
            {"label": item.description, "quantity": str(item.quantity), "total": str(item.total_price)}
            for item in sale.items.all() if item.deleted_at is None
        ],
        "payments": [
            {"method": payment.method, "amount": str(payment.amount), "paid_at": payment.paid_at}
            for payment in sale.payments.all() if payment.deleted_at is None
        ],
        "subtotal": str(sale.subtotal), "discount": str(sale.discount_amount), "total": str(sale.total_amount),
        "balance_due": str(sale.balance_due), "notes": sale.notes,
    }


def account_entry(account):
    subtotal = sum(float(item.get("price") or 0) * float(item.get("quantity") or 0) for item in account.items)
    discount = min(float(account.discount_amount), subtotal)
    if account.status not in CLOSED_STATUSES:
        state = "open"
    else:
        state = "merged" if account.notes.startswith("Junta a ") else "cancelled"
    return {
        "id": str(account.id), "state": state, "department": account.department, "label": account.label,
        "customer": account.customer.full_name if account.customer else account.client_name,
        "phone": account.customer.phone if account.customer else account.phone,
        "responsible": person(account.responsible), "at": account.created_at if state == "open" else account.updated_at, "receipt_number": "",
        "items": [
            {
                "label": item.get("label", ""), "quantity": str(item.get("quantity") or 0),
                "total": f"{float(item.get('price') or 0) * float(item.get('quantity') or 0):.2f}",
            }
            for item in account.items
        ],
        "payments": [], "subtotal": f"{subtotal:.2f}", "discount": f"{discount:.2f}", "total": f"{subtotal - discount:.2f}",
        "balance_due": "0.00", "notes": account.notes,
    }


def account_history(department, start, end):
    """Contas do período. As que estão abertas aparecem sempre, por mais antigas que sejam."""
    sales = (
        Sale.objects.annotate(sold_at=Coalesce("receipt_issued_at", "created_at"))
        .filter(
            # Um consumo do bar pago na conta da barbearia também faz parte da história do bar.
            Q(department=department) | Q(items__product__department=department) | Q(items__service__department=department),
            sold_at__gte=start, sold_at__lt=end, deleted_at__isnull=True,
        )
        .exclude(status=Sale.Status.DRAFT)
        .select_related("customer", "seller__user")
        .prefetch_related("items", "payments")
        .distinct()
        .order_by("-sold_at")
    )[: HISTORY_LIMIT + 1]
    accounts = (
        OperationalSession.objects.filter(department=department, deleted_at__isnull=True)
        .exclude(items=[])
        .exclude(status=OperationalSession.Status.COMPLETED)
        .filter(~Q(status=OperationalSession.Status.CANCELLED) | Q(updated_at__gte=start, updated_at__lt=end))
        .select_related("customer", "responsible__user")
    )
    entries = [*map(sale_entry, sales), *map(account_entry, accounts)]
    entries.sort(key=lambda entry: entry["at"], reverse=True)
    return {"results": entries, "truncated": len(sales) > HISTORY_LIMIT}
