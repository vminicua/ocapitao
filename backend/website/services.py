"""Troca de dados com o site: recebe marcações e envia agenda, contas e vendas.

O computador da loja não é acessível da internet, por isso é sempre ele que liga ao site.
"""
import hashlib
import logging
import secrets
import time as clock
from datetime import datetime, timedelta, timezone as dt_timezone
from urllib.parse import urlparse
from uuid import UUID

import requests
from django.db import IntegrityError, close_old_connections, transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import User
from barbershop.menu import OFFICIAL_MENU
from barbershop.models import Appointment, Service
from barbershop.scheduling import (
    appointments_between, blocks_between, bookable_employees, current_settings, slot_problem,
)
from customers.models import Customer
from pos.models import Sale

from .models import WebsiteLink

logger = logging.getLogger(__name__)

# Para quem marca sem dizer o serviço. Está inativo: não aparece nos preços e a caixa não o cobra.
UNDECIDED_SERVICE = UUID("0ca91700-0000-4000-8000-000000000001")
KEYRING_SERVICE = "O Capitao Site"
INTERVAL_SECONDS = 60
TIMEOUT = 25
PAST_DAYS, FUTURE_DAYS = 31, 45
SALES_BATCH = 300


class WebsiteError(Exception):
    pass


def valid_base_url(value: str) -> str:
    """Só HTTPS: por esta ligação passam contas e vendas. HTTP apenas em testes neste computador."""
    url = (value or "").strip().rstrip("/")
    if "://" not in url:
        url = f"https://{url}"
    parts = urlparse(url)
    if not parts.hostname or (parts.scheme != "https" and parts.hostname not in ("localhost", "127.0.0.1")):
        raise WebsiteError("O endereço do site tem de começar por https://.")
    return url


def create_key(base_url: str) -> str:
    """Cria a chave, guarda-a no cofre do Windows e devolve o código a colar no site.

    O código é só a impressão digital da chave: quem o vir não consegue usar a ligação.
    """
    import keyring

    key = secrets.token_urlsafe(48)
    keyring.set_password(KEYRING_SERVICE, base_url, key)
    return hashlib.sha256(key.encode()).hexdigest()


def read_key(base_url: str) -> str:
    import keyring

    return keyring.get_password(KEYRING_SERVICE, base_url) or ""


def stamp(value) -> int:
    return int(value.timestamp())


def display_name(user) -> str:
    return user.get_full_name().strip() or user.username


# ---------------------------------------------------------------- receber marcações

def undecided_service() -> Service:
    service, _ = Service.objects.update_or_create(pk=UNDECIDED_SERVICE, defaults={
        "department": Appointment.Department.BARBERSHOP, "category": "Site", "name": "Serviço por escolher",
        "duration_minutes": 30, "price": 0, "active": False, "deleted_at": None,
    })
    return service


def _find_customer(name: str, phone: str) -> tuple[Customer, str]:
    digits = "".join(char for char in phone if char.isdigit())
    if len(digits) == 12 and digits.startswith("258"):
        digits = digits[3:]
    customer = (
        Customer.objects.filter(phone__endswith=digits[-9:], deleted_at__isnull=True).order_by("created_at").first()
    )
    if customer is None:
        return Customer.objects.create(full_name=name, phone=digits), ""
    same = customer.full_name.strip().casefold() == name.casefold()
    return customer, "" if same else f"No site escreveu o nome: {name}."


def import_booking(data: dict) -> dict:
    """Grava na agenda uma marcação do site. Pode ser repetida sem duplicar."""
    result = {"id": str(data.get("id", "")), "estado": "recebida"}
    try:
        booking_id = UUID(str(data["id"]))
        name = " ".join(str(data["nome"]).split())[:150]
        phone = str(data["telefone"])[:25]
        start = datetime.fromtimestamp(int(data["inicio"]), tz=dt_timezone.utc)
        service_id = UUID(str(data["servico"])) if data["servico"] else None
        wanted = str(data["barbeiro"])
        if not name or sum(char.isdigit() for char in phone) < 8:
            raise ValueError
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return {**result, "estado": "recusada", "motivo": "Dados incompletos."}
    if Appointment.objects.filter(pk=booking_id).exists():
        return result
    service = undecided_service() if service_id is None else Service.objects.filter(
        pk=service_id, department=Appointment.Department.BARBERSHOP, deleted_at__isnull=True
    ).first()
    team = bookable_employees(Appointment.Department.BARBERSHOP)
    if service is None or not team:
        return {**result, "estado": "recusada", "motivo": "O serviço ou o barbeiro já não existe."}

    employee = next((item for item in team if str(item.pk) == wanted), None)
    end = start + timedelta(minutes=service.duration_minutes)
    problem = slot_problem(employee, start, end) if employee else "O barbeiro escolhido já não está disponível."
    if problem and (data.get("qualquer") or employee is None):
        free = next((item for item in team if slot_problem(item, start, end) is None), None)
        if free:
            problem = None if data.get("qualquer") else problem
            employee = free
    employee = employee or team[0]

    notes = ["Marcação feita no site."]
    if service_id is None:
        notes.append("Escolha o serviço antes de cobrar.")
    if problem:
        # O cliente já recebeu a resposta do site: a marcação entra e a casa resolve com ele.
        notes.append(f"ATENÇÃO: {problem} Contacte o cliente.")
    try:
        with transaction.atomic():
            customer, remark = _find_customer(name, phone)
            if remark:
                notes.append(remark)
            Appointment.objects.create(
                pk=booking_id, department=Appointment.Department.BARBERSHOP, customer=customer, employee=employee,
                service=service, scheduled_for=start, duration_minutes=service.duration_minutes,
                price=service.price, status=Appointment.Status.SCHEDULED, notes=" ".join(notes),
            )
    except IntegrityError:
        if not Appointment.objects.filter(pk=booking_id).exists():
            raise
    return {**result, "conflito": bool(problem)}


# ---------------------------------------------------------------- enviar dados

def _accounts(team_ids: set) -> list[dict]:
    """Contas que podem entrar no site, só com a versão cifrada do PIN ou da password."""
    accounts = []
    users = User.objects.filter(is_active=True).select_related("role", "employee_profile", "website_password")
    for user in users:
        employee = getattr(user, "employee_profile", None)
        if employee and (employee.deleted_at or not employee.is_active_employee):
            employee = None
        if user.is_superuser or getattr(user.role, "code", "") == "admin":
            role, secret = "admin", getattr(getattr(user, "website_password", None), "password", "")
        elif employee and employee.pk in team_ids and not user.force_password_change:
            role, secret = "barbeiro", user.password
        else:
            continue
        if not secret.startswith("pbkdf2_sha256$"):
            continue
        logins = {value.strip().casefold() for value in (user.username, user.email, user.first_name) if value.strip()}
        accounts.append({
            "id": user.pk, "nome": display_name(user), "entradas": sorted(logins), "papel": role,
            "colaborador": str(employee.pk) if employee else "", "segredo": secret,
        })
    return accounts


def build_snapshot(now=None) -> dict:
    now = now or timezone.now()
    config = current_settings()
    start, end = now - timedelta(days=PAST_DAYS), now + timedelta(days=FUTURE_DAYS)
    team = bookable_employees(Appointment.Department.BARBERSHOP)
    ids = [employee.pk for employee in team]

    busy = [(item.employee_id, item.scheduled_for, item.ends_at) for item in appointments_between(ids, now, end)]
    for block, period in blocks_between(ids, now, end):
        busy += [(pk, *period) for pk in ([block.employee_id] if block.employee_id else ids)]

    order = {item[1]: index for index, item in enumerate(OFFICIAL_MENU)}
    services = Service.objects.filter(
        department=Appointment.Department.BARBERSHOP, active=True, deleted_at__isnull=True, duration_minutes__gt=0
    )
    agenda = Appointment.objects.filter(
        department=Appointment.Department.BARBERSHOP, deleted_at__isnull=True,
        scheduled_for__gte=start, scheduled_for__lt=end,
    ).select_related("customer", "service").prefetch_related("extra_services")
    return {
        "negocio": {
            "nome": config.business_name, "morada": config.address, "cidade": config.city, "telefone": config.phone,
            "email": config.email, "moeda": config.currency_symbol, "fuso": timezone.get_default_timezone_name(),
            "abre": config.opening_time.strftime("%H:%M"), "fecha": config.closing_time.strftime("%H:%M"),
            "dias_fechados": config.closed_weekdays or [], "passo": max(5, config.appointment_slot_minutes),
        },
        "servicos": [
            {"id": str(item.pk), "categoria": item.category, "nome": item.name, "minutos": item.duration_minutes,
             "preco": str(item.price), "descricao": item.description}
            for item in sorted(services, key=lambda item: (order.get(item.name, len(order)), item.category, item.name))
        ],
        "barbeiros": [{"id": str(item.pk), "nome": item.user.first_name.strip() or display_name(item.user)} for item in team],
        "ocupado": [{"barbeiro": str(pk), "inicio": stamp(begin), "fim": stamp(finish)} for pk, begin, finish in busy],
        "marcacoes": [
            {"id": str(item.pk), "barbeiro": str(item.employee_id), "inicio": stamp(item.scheduled_for),
             "fim": stamp(item.ends_at), "cliente": item.customer.full_name, "estado": item.status,
             "servico": ", ".join([item.service.name, *(extra.name for extra in item.extra_services.all())])}
            for item in agenda
        ],
        "contas": _accounts(set(ids)),
    }


def sale_row(sale: Sale) -> dict:
    """Venda sem dados do cliente: o resumo financeiro não precisa deles."""
    if sale.deleted_at or sale.status == Sale.Status.DRAFT:
        return {"id": str(sale.pk), "apagada": True}
    payments: dict[str, float] = {}
    for payment in sale.payments.all():
        if payment.deleted_at is None:
            payments[payment.method] = payments.get(payment.method, 0) + payment.amount
    items = [item.description for item in sale.items.all() if item.deleted_at is None]
    return {
        "id": str(sale.pk), "em": stamp(sale.created_at), "area": sale.department, "estado": sale.status,
        "descricao": ", ".join(items)[:250], "vendedor": display_name(sale.seller.user) if sale.seller else "",
        "recibo": sale.receipt_number or "", "total": str(sale.total_amount), "desconto": str(sale.discount_amount),
        "divida": str(sale.balance_due), "pagamentos": {method: str(amount) for method, amount in payments.items()},
    }


def changed_sales(since):
    sales = Sale.objects.select_related("seller__user").prefetch_related("items", "payments").order_by("created_at")
    if since:
        sales = sales.filter(
            Q(updated_at__gte=since) | Q(payments__updated_at__gte=since) | Q(items__updated_at__gte=since)
        ).distinct()
    return list(sales)


class WebsiteClient:
    def __init__(self, base_url: str, key: str):
        self.base_url, self.key = valid_base_url(base_url), key

    def call(self, method: str, path: str, payload: dict | None = None) -> dict:
        try:
            response = requests.request(
                method, f"{self.base_url}/wp-json/ocapitao/v1/loja/{path}", json=payload, timeout=TIMEOUT,
                headers={"X-Capitao-Chave": self.key, "User-Agent": "OCapitao-Loja/1.0"},
                # Um redirecionamento poderia levar a chave para outro endereço.
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise WebsiteError("Sem ligação ao site.") from exc
        if response.status_code in (401, 403):
            raise WebsiteError("O site não aceitou a chave deste computador. Repita a ligação.")
        if response.status_code != 200:
            raise WebsiteError(f"O site respondeu com o erro {response.status_code}.")
        try:
            return response.json()
        except ValueError as exc:
            raise WebsiteError("O site deu uma resposta que não se percebe.") from exc


def synchronise(link: WebsiteLink, client: WebsiteClient | None = None) -> dict:
    """Um ciclo completo. Em caso de falha nada se perde: o ciclo seguinte repete."""
    started = timezone.now()
    try:
        client = client or WebsiteClient(link.base_url, read_key(link.base_url))
        if not client.key:
            raise WebsiteError("Falta a chave do site neste computador. Repita a ligação.")
        results = []
        for booking in client.call("GET", "pendentes").get("marcacoes", []):
            try:
                results.append(import_booking(booking))
            except Exception:  # noqa: BLE001 - uma marcação com erro não pode travar as outras
                logger.exception("Falhou a marcação %s do site.", booking.get("id"))
        # A resposta e a agenda seguem juntas, para a hora nunca aparecer livre entre as duas.
        client.call("POST", "agenda", {"resultados": results, **build_snapshot()})

        today = timezone.localdate()
        since = link.sales_cursor
        if since and link.full_sales_on != today:
            since = min(since, started - timedelta(days=90))
        sales = changed_sales(since)
        for index in range(0, len(sales), SALES_BATCH):
            client.call("POST", "vendas", {"vendas": [sale_row(sale) for sale in sales[index:index + SALES_BATCH]]})
        link.sales_cursor, link.full_sales_on = started - timedelta(minutes=1), today
        link.last_success_at, link.last_error = timezone.now(), ""
    except WebsiteError as exc:
        link.last_error = str(exc)
        raise
    finally:
        # Só estes campos, e só se a ligação ainda existir.
        WebsiteLink.objects.filter(pk=link.pk).update(
            sales_cursor=link.sales_cursor, full_sales_on=link.full_sales_on,
            last_success_at=link.last_success_at, last_error=link.last_error,
        )
    return {"marcacoes": len(results), "conflitos": sum(bool(item.get("conflito")) for item in results), "vendas": len(sales)}


def run_forever():
    clock.sleep(5)
    while True:
        try:
            close_old_connections()
            link = WebsiteLink.objects.filter(enabled=True).first()
            if link:
                synchronise(link)
        except WebsiteError as exc:
            logger.warning("Site: %s", exc)
        except Exception:  # noqa: BLE001 - o ciclo tem de sobreviver a qualquer erro
            logger.exception("Falhou a sincronização com o site.")
        finally:
            close_old_connections()
        clock.sleep(INTERVAL_SECONDS)
