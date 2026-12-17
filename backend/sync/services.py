import threading
import time
from dataclasses import dataclass, field as dataclass_field
from datetime import timedelta
from urllib.parse import urlparse

import pymysql
import requests
from django.apps import apps
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import DatabaseError, transaction
from django.db.models import Q
from django.utils import timezone

from config.common.models import SyncStatus

from .models import SyncCursor, SyncLog, SyncQueue
from .state import suppress_sync_signals


MODEL_ENDPOINTS = {
    "accounts.Permission": "permissions",
    "accounts.Role": "roles",
    "accounts.Employee": "employees",
    "customers.Customer": "customers",
    "customers.LoyaltyProgram": "loyalty-programs",
    "customers.Promotion": "promotions",
    "customers.PromotionRedemption": "promotion-redemptions",
    "customers.LoyaltyLedger": "loyalty-ledger",
    "barbershop.ServiceCategory": "service-categories",
    "barbershop.Service": "services",
    "barbershop.Appointment": "appointments",
    "barbershop.ScheduleBlock": "schedule-blocks",
    "bar.ProductCategory": "product-categories",
    "bar.Product": "products",
    "inventory.StockMovement": "stock-movements",
    "inventory.Supplier": "suppliers",
    "inventory.StockLocation": "stock-locations",
    "inventory.StockBalance": "stock-balances",
    "inventory.PurchaseOrder": "purchase-orders",
    "inventory.PurchaseOrderItem": "purchase-order-items",
    "inventory.StockLot": "stock-lots",
    "inventory.StockCount": "stock-counts",
    "inventory.StockCountLine": "stock-count-lines",
    "inventory.StockTransfer": "stock-transfers",
    "carwash.Vehicle": "vehicles",
    "pos.CashSession": "cash-sessions",
    "pos.CashMovement": "cash-movements",
    "pos.OperationalSession": "operational-sessions",
    "pos.Sale": "sales",
    "pos.SaleItem": "sale-items",
    "pos.Payment": "payments",
    "pos.Commission": "commissions",
    "reports.DailySnapshot": "daily-snapshots",
    "settings_app.Settings": "settings",
}

# Chaves que identificam o mesmo registo em bases criadas separadamente (por exemplo,
# depois de instalar a aplicação noutro computador), onde os UUID são diferentes.
NATURAL_KEYS = {
    "accounts.Permission": ("code",),
    "accounts.Role": ("code",),
    "accounts.Employee": ("user",),
    "barbershop.ServiceCategory": ("department", "name", "parent"),
    "barbershop.Service": ("department", "name"),
    "bar.ProductCategory": ("department", "name", "parent"),
    "bar.Product": ("sku",),
    "inventory.StockLocation": ("name",),
    "settings_app.Settings": ("business_name",),
}
IGNORED_IN_COMPARISON = {"id", "sync_status", "updated_at", "created_at", "remote_id"}


@dataclass
class RemoteAPIClient:
    base_url: str = settings.REMOTE_API_BASE_URL
    access_token: str = ""
    # Uma só ligação para todo o envio: a API cloud reaproveita também a do MySQL, que demora a abrir.
    session: requests.Session = dataclass_field(default_factory=requests.Session, repr=False)

    def is_configured(self) -> bool:
        return bool(self.base_url)

    def is_online(self) -> bool:
        if not self.is_configured():
            return False
        try:
            response = requests.get(
                f"{self.base_url}/ping/",
                # A API cloud chega por um túnel local: se não houver túnel, saber logo em vez de esperar.
                timeout=(0.3 if urlparse(self.base_url).hostname in ("127.0.0.1", "localhost") else settings.SYNC_HEALTH_TIMEOUT, settings.SYNC_HEALTH_TIMEOUT),
            )
            return response.ok
        except requests.RequestException:
            return False

    def authenticate(self) -> None:
        response = self.session.post(
            f"{self.base_url}/auth/token/",
            json={"email": settings.SYNC_API_EMAIL, "password": settings.SYNC_API_PASSWORD},
            timeout=settings.SYNC_REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        self.access_token = response.json()["access"]

    def request(self, method: str, path: str, payload: dict | None = None, params: dict | None = None):
        # O login remoto aceita 5 pedidos por minuto, por isso o token é reutilizado.
        can_login = bool(settings.SYNC_API_EMAIL and settings.SYNC_API_PASSWORD)
        if can_login and not self.access_token:
            self.authenticate()
        response = self._send(method, path, payload, params)
        if response.status_code == 401 and can_login:
            self.authenticate()
            response = self._send(method, path, payload, params)
        return response

    def _send(self, method, path, payload, params):
        headers = {"Authorization": f"Bearer {self.access_token}"} if self.access_token else {}
        return self.session.request(
            method=method,
            url=f"{self.base_url}/{path.lstrip('/')}",
            json=payload,
            params=params,
            headers=headers,
            timeout=settings.SYNC_REQUEST_TIMEOUT,
        )

    def get_feed(self, since=None):
        response = self.request("GET", "sync/feed/", params={"since": since.isoformat()} if since else None)
        response.raise_for_status()
        return response.json()


class SyncService:
    _running = threading.Lock()
    _database_ok_until = 0.0

    def __init__(self):
        self.client = RemoteAPIClient()

    def _check_database_connection(self) -> tuple[bool, str]:
        connection = None
        try:
            connection = pymysql.connect(
                host=settings.MYSQL_HOST,
                port=settings.MYSQL_PORT,
                database=settings.MYSQL_DB,
                user=settings.MYSQL_USER,
                password=settings.MYSQL_PASSWORD,
                connect_timeout=settings.SYNC_HEALTH_TIMEOUT,
                charset="utf8mb4",
            )
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            return True, "Ligação MySQL estabelecida com sucesso."
        except Exception as exc:  # noqa: BLE001
            return False, str(exc)
        finally:
            if connection is not None:
                connection.close()

    def status(self) -> dict:
        pending_count = SyncQueue.objects.filter(status=SyncStatus.PENDING).count()
        attention_count = SyncQueue.objects.filter(status__in=[SyncQueue.Status.CONFLICT, SyncQueue.Status.FAILED]).count()

        if not settings.SYNC_ENABLED:
            database_online, database_error = self._check_database_connection()
            return {
                "api_online": True,
                "online": database_online,
                "remote_api_online": True,
                "database_online": database_online,
                "postgres_online": database_online,
                "pending_count": pending_count,
                "mode": "online" if database_online else "offline",
                "label": "API cloud ligada ao MySQL" if database_online else "API cloud sem MySQL",
                "last_error": "" if database_online else database_error,
            }

        remote_api_online = self.client.is_online()
        database_online = False
        database_error = ""

        if remote_api_online:
            # Abrir o MySQL pelo túnel demora segundos e a app pergunta o estado a cada poucos segundos.
            database_online = time.monotonic() < SyncService._database_ok_until
            if not database_online:
                database_online, database_error = self._check_database_connection()
                if database_online:
                    SyncService._database_ok_until = time.monotonic() + 30

        cloud_connected = remote_api_online and database_online

        if cloud_connected:
            label = "Cloud ligada ao MySQL"
            last_error = ""
        elif remote_api_online:
            label = "API cloud ativa, mas MySQL indisponível"
            last_error = database_error or "A API cloud respondeu, mas a base de dados MySQL ainda não ficou pronta."
        else:
            label = "Modo local ativo"
            last_error = "A cloud não está disponível neste momento. A app continua a funcionar localmente."

        return {
            "api_online": True,
            "online": cloud_connected,
            "remote_api_online": remote_api_online,
            "database_online": database_online,
            "postgres_online": database_online,
            "pending_count": pending_count,
            "attention_count": attention_count,
            "mode": "online" if cloud_connected else "offline",
            "label": label,
            "last_error": last_error,
        }

    def sync_pending(self) -> dict:
        # O envio automático e o botão da app não podem mandar os mesmos registos ao mesmo tempo.
        if not self._running.acquire(blocking=False):
            return {"ok": True, "message": "Já está uma sincronização em curso.", "synced_count": 0, "failed_count": 0}
        try:
            return self._sync_pending()
        finally:
            self._running.release()

    @staticmethod
    def _ready_items():
        return SyncQueue.objects.filter(status=SyncStatus.PENDING).filter(
            Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=timezone.now())
        )

    @classmethod
    def has_ready_items(cls) -> bool:
        return cls._ready_items().exists()

    def _sync_pending(self) -> dict:
        log = SyncLog.objects.create(status=SyncLog.Status.RUNNING, message="Sincronização iniciada.")
        if not settings.SYNC_ENABLED:
            log.status = SyncLog.Status.FAILED
            log.message = "A sincronização só está ativa no modo local."
            log.save(update_fields=["status", "message", "updated_at"])
            return {"ok": False, "message": log.message}

        if not self.client.is_online():
            log.status = SyncLog.Status.OFFLINE
            log.message = "Sem ligação à API remota."
            log.save(update_fields=["status", "message", "updated_at"])
            return {"ok": False, "message": log.message}

        pull_result = self.pull_remote()
        queue_items = list(
            self._ready_items()
            .order_by("created_at")[: settings.SYNC_BATCH_SIZE]
        )
        synced_count = 0
        failed_count = 0
        details: list[dict] = []

        for item in queue_items:
            if item.model_label not in MODEL_ENDPOINTS:
                failed_count += 1
                item.status = SyncStatus.CONFLICT
                item.last_error = "Modelo sem endpoint configurado."
                item.attempts += 1
                item.last_attempt_at = timezone.now()
                item.save(update_fields=["status", "last_error", "attempts", "last_attempt_at", "updated_at"])
                continue

            try:
                target_id = self._dispatch_item(item)
                # Se o registo mudou durante o envio, a versão nova continua pendente.
                SyncQueue.objects.filter(pk=item.pk, updated_at=item.updated_at).update(
                    status=SyncStatus.SYNCED, last_error="", attempts=item.attempts + 1,
                    last_attempt_at=timezone.now(), updated_at=timezone.now(),
                )
                self._mark_model_as_synced(item, target_id)
                synced_count += 1
                details.append({"object_id": str(item.object_id), "status": "synced"})
            except requests.RequestException as exc:
                failed_count += 1
                item.status = SyncQueue.Status.FAILED if item.attempts + 1 >= 8 else SyncStatus.PENDING
                item.last_error = str(exc)
                item.attempts += 1
                item.last_attempt_at = timezone.now()
                delay = min(3600, 2 ** min(item.attempts, 10))
                item.next_attempt_at = timezone.now() + timedelta(seconds=delay)
                item.save(update_fields=["status", "last_error", "attempts", "last_attempt_at", "next_attempt_at", "updated_at"])
                details.append({"object_id": str(item.object_id), "status": "failed", "error": str(exc)})

        log.status = SyncLog.Status.SUCCESS if failed_count == 0 else SyncLog.Status.PARTIAL
        log.synced_count = synced_count
        log.failed_count = failed_count
        log.details = {"pull": pull_result, "items": details}
        log.message = "Sincronização concluída."
        log.save(update_fields=["status", "synced_count", "failed_count", "details", "message", "updated_at"])
        return {
            "ok": failed_count == 0,
            "message": log.message,
            "synced_count": synced_count,
            "failed_count": failed_count,
        }

    def _dispatch_item(self, item: SyncQueue) -> str:
        target_id, payload = self._to_remote(item)
        response = self.client.request("POST", "sync/push/", {
            "model_label": item.model_label, "object_id": target_id, "payload": payload,
        })
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail", "")
            except (ValueError, AttributeError):
                detail = ""
            raise requests.HTTPError(str(detail or f"A API cloud respondeu {response.status_code}."), response=response)
        return target_id

    def _to_remote(self, item: SyncQueue) -> tuple[str, dict]:
        """Traduz os ids locais da fila para os ids que os mesmos registos têm na cloud."""
        model = apps.get_model(item.model_label)

        def remote_ids(related_model, ids):
            rows = related_model.objects.filter(pk__in=ids).values_list("pk", "remote_id")
            return {str(pk): str(remote_id or pk) for pk, remote_id in rows}

        payload = dict(item.payload)
        for field in model._meta.get_fields():
            value = payload.get(field.name)
            if not value or not field.is_relation or field.auto_created or not hasattr(field.related_model, "remote_id"):
                continue
            if field.many_to_many:
                mapping = remote_ids(field.related_model, value)
                payload[field.name] = [mapping.get(str(pk), str(pk)) for pk in value]
            else:
                payload[field.name] = remote_ids(field.related_model, [value]).get(str(value), str(value))
        target_id = remote_ids(model, [item.object_id]).get(str(item.object_id), str(item.object_id))
        return target_id, payload

    @staticmethod
    def _comparable(payload: dict) -> dict:
        return {
            key: sorted(value) if isinstance(value, list) and all(isinstance(entry, str) for entry in value) else value
            for key, value in payload.items()
            # O id do utilizador é próprio de cada base; quem o identifica é o email que vai ao lado.
            if key not in IGNORED_IN_COMPARISON and f"{key}__email" not in payload
        }

    @transaction.atomic
    def _mark_model_as_synced(self, item: SyncQueue, remote_id=None):
        app_label, model_name = item.model_label.split(".")
        model = apps.get_model(app_label, model_name)
        model.objects.filter(pk=item.object_id).update(
            remote_id=remote_id or item.object_id,
            sync_status=SyncStatus.SYNCED,
            updated_at=timezone.now(),
        )

    def pull_remote(self) -> dict:
        from django.utils.dateparse import parse_datetime

        cursor, _ = SyncCursor.objects.get_or_create(model_label="__feed__")
        counts = {"applied": 0, "conflict": 0, "deferred": 0}
        errors: list[str] = []
        deferred: list[dict] = []
        order = {label: index for index, label in enumerate(MODEL_ENDPOINTS)}
        since = cursor.last_pulled_at
        while True:
            try:
                feed = self.client.get_feed(since)
            except requests.RequestException as exc:
                return {"downloaded": counts["applied"], "conflicts": counts["conflict"], "error": str(exc)}
            entries = [entry for entry in feed.get("results", []) if entry.get("model_label") in MODEL_ENDPOINTS]
            entries.sort(key=lambda entry: (order[entry["model_label"]], entry.get("updated_at", "")))
            for entry in entries:
                outcome, _ = self._receive_entry(entry)
                if outcome == "deferred":
                    deferred.append(entry)
                else:
                    counts[outcome] += 1
            next_since = parse_datetime(feed.get("server_time") or "")
            if feed.get("has_more") and entries:
                last = max(parse_datetime(entry["updated_at"]) for entry in entries)
                next_since = last - timedelta(microseconds=1)
            stalled = next_since is None or (since is not None and next_since <= since)
            since = next_since or since
            if not feed.get("has_more") or stalled:
                break

        # Uma relação pode chegar numa página posterior; repetir enquanto houver progresso.
        while deferred:
            remaining = []
            errors = []
            for entry in deferred:
                outcome, error = self._receive_entry(entry)
                if outcome == "deferred":
                    remaining.append(entry)
                    errors.append(error)
                else:
                    counts[outcome] += 1
            if len(remaining) == len(deferred):
                break
            deferred = remaining
        counts["deferred"] = len(deferred)
        if since and not deferred:
            cursor.last_pulled_at = since
            cursor.save(update_fields=["last_pulled_at", "updated_at"])
        return {
            "downloaded": counts["applied"], "conflicts": counts["conflict"],
            "deferred": counts["deferred"], "errors": errors[:20],
        }

    def _receive_entry(self, entry: dict) -> tuple[str, str]:
        model_label, object_id = entry["model_label"], entry.get("object_id")
        payload = entry.get("payload") or {}
        try:
            with transaction.atomic(), suppress_sync_signals():
                instance, newly_linked = self._find_instance(model_label, object_id, payload)
                pending = instance and SyncQueue.objects.filter(
                    model_label=model_label, object_id=instance.pk,
                    status__in=[SyncQueue.Status.PENDING, SyncQueue.Status.CONFLICT, SyncQueue.Status.FAILED],
                ).first()
                if pending and not newly_linked:
                    remote = self._comparable(payload)
                    if self._comparable(self._to_remote(pending)[1]) == remote:
                        pending.status = SyncQueue.Status.SYNCED
                        pending.last_error = ""
                        pending.save(update_fields=["status", "last_error", "updated_at"])
                        self._mark_model_as_synced(pending, object_id)
                        return "applied", ""
                    last_sent = SyncQueue.objects.filter(
                        model_label=model_label, object_id=instance.pk, status=SyncQueue.Status.SYNCED,
                    ).order_by("-updated_at").first()
                    if last_sent and self._comparable(self._to_remote(last_sent)[1]) == remote:
                        # É o eco do nosso último envio: a cloud não mudou entretanto.
                        return "applied", ""
                    if pending.status != SyncQueue.Status.CONFLICT:
                        pending.status = SyncQueue.Status.CONFLICT
                        pending.last_error = "O registo foi alterado localmente e na cloud desde a última sincronização."
                        pending.save(update_fields=["status", "last_error", "updated_at"])
                    return "conflict", ""
                if not self.apply_entry(model_label, object_id, payload):
                    return "deferred", f"{model_label} {object_id}: registo relacionado em falta."
                if pending:
                    # Primeira ligação entre duas instalações: prevalece a cloud, para que os
                    # dados iniciais de um computador novo não substituam os do negócio.
                    pending.delete()
                return "applied", ""
        except (DatabaseError, ValidationError, ValueError, TypeError) as exc:
            return "deferred", f"{model_label} {object_id}: {exc}"

    @staticmethod
    def _resolve_relation(field, value, payload):
        related_model = field.related_model
        if related_model._meta.label == "accounts.User":
            email = payload.get(f"{field.name}__email")
            if email:
                return related_model.objects.filter(email__iexact=email).first()
            return related_model.objects.filter(pk=value).first()
        return related_model.objects.filter(Q(pk=value) | Q(remote_id=value)).first()

    def _find_instance(self, model_label: str, object_id: str, payload: dict):
        """Devolve (registo, ligado_agora); ligado_agora indica que só coincidiu pela chave natural."""
        model = apps.get_model(model_label)
        instance = model.objects.filter(Q(pk=object_id) | Q(remote_id=object_id)).first()
        if instance or model_label not in NATURAL_KEYS:
            return instance, False
        lookup = {}
        for name in NATURAL_KEYS[model_label]:
            if name not in payload:
                return None, False
            field, value = model._meta.get_field(name), payload[name]
            if field.is_relation and value:
                value = self._resolve_relation(field, value, payload)
                if value is None:
                    return None, False
            lookup[f"{name}__isnull" if value is None else name] = True if value is None else value
        # Só registos nunca sincronizados; os restantes já têm correspondência na cloud.
        instance = model.objects.filter(**lookup, remote_id__isnull=True).first()
        return instance, instance is not None

    def _ensure_employee_user(self, payload: dict) -> None:
        from accounts.models import Role, User

        email, profile = payload.get("user__email"), payload.get("user__profile")
        if not email or not profile or User.objects.filter(email__iexact=email).exists():
            return
        username = profile.get("username") or email
        if User.objects.filter(username=username).exists():
            username = email
        # password=None cria a conta sem PIN utilizável; o administrador define-o localmente.
        User.objects.create_user(
            email=email, password=None, username=username, first_name=profile.get("first_name", ""),
            last_name=profile.get("last_name", ""), phone=profile.get("phone", ""),
            is_active=bool(profile.get("is_active", True)), force_password_change=True,
            role=Role.objects.filter(code=profile.get("role_code")).first(),
        )

    @transaction.atomic
    def apply_entry(self, model_label: str, object_id: str, payload: dict) -> bool:
        """Grava um registo replicado. Devolve False se faltar um registo relacionado."""
        model = apps.get_model(model_label)
        if model_label == "accounts.Employee":
            self._ensure_employee_user(payload)
        instance, _ = self._find_instance(model_label, object_id, payload)
        values = {}
        m2m_values = {}
        for field in model._meta.get_fields():
            if field.auto_created or field.name not in payload or field.name in {"created_at", "updated_at"}:
                continue
            if getattr(field, "primary_key", False):
                continue
            value = payload[field.name]
            if field.many_to_many:
                related = field.related_model.objects.filter(Q(pk__in=value) | Q(remote_id__in=value))
                if related.count() < len(set(value)):
                    return False
                m2m_values[field.name] = list(related)
            elif field.is_relation and value:
                related = self._resolve_relation(field, value, payload)
                if related is None and not (field.null and field.related_model._meta.label == "accounts.User"):
                    return False
                values[field.attname] = related.pk if related else None
            elif field.is_relation:
                values[field.attname] = None
            else:
                values[field.name] = field.to_python(value)
        values["remote_id"] = object_id
        values["sync_status"] = SyncStatus.SYNCED
        if instance:
            for key, value in values.items():
                setattr(instance, key, value)
            instance.save()
        else:
            instance = model.objects.create(pk=object_id, **values)
        if payload.get("created_at"):
            model.objects.filter(pk=instance.pk).update(created_at=payload["created_at"])
        for field_name, related in m2m_values.items():
            getattr(instance, field_name).set(related)
        return True
