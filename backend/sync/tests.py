import json
import sqlite3
import tempfile
import time
from contextlib import closing
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import requests
from django.test import TestCase
from django.utils import timezone

from rest_framework.test import APIClient

from accounts.models import User
from bar.models import Product, ProductCategory
from customers.models import Customer
from inventory.models import StockMovement
from config.common.models import SyncStatus

from .backup import BackupService
from .models import SyncQueue
from .services import RemoteAPIClient, SyncService
from .state import suppress_sync_signals
from .utils import serialize_instance


class FakeRemoteClient:
    def __init__(self, feed=None, error=None):
        self.feed = feed or {"results": [], "server_time": timezone.now().isoformat()}
        self.error = error
        self.calls = []

    def is_online(self):
        return True

    def get_feed(self, since=None):
        return self.feed

    def request(self, method, path, payload=None):
        self.calls.append((method, path))
        if self.error:
            raise self.error
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps({"id": str(payload.get("id"))}).encode()
        return response


class SynchronizationTests(TestCase):
    def test_repeated_updates_are_compacted_into_one_pending_item(self):
        customer = Customer.objects.create(full_name="Cliente Offline", phone="841111111")
        customer.notes = "primeira alteração"
        customer.save()
        customer.notes = "última alteração"
        customer.save()
        queue = SyncQueue.objects.filter(model_label="customers.Customer", object_id=customer.id)
        self.assertEqual(queue.count(), 1)
        self.assertEqual(queue.get().payload["notes"], "última alteração")

    def test_remote_record_is_downloaded_without_creating_upload(self):
        remote_id = uuid4()
        service = SyncService()
        service.client = FakeRemoteClient({
            "results": [{
                "model_label": "customers.Customer", "object_id": str(remote_id),
                "updated_at": timezone.now().isoformat(),
                "payload": {"id": str(remote_id), "full_name": "Cliente Cloud", "phone": "842222222", "email": "", "address": "", "birth_date": None, "preferred_barber": None, "loyalty_points": 0, "notes": "", "active": True, "deleted_at": None},
            }],
            "server_time": timezone.now().isoformat(),
        })
        result = service.pull_remote()
        self.assertEqual(result["downloaded"], 1)
        self.assertTrue(Customer.objects.filter(remote_id=remote_id, full_name="Cliente Cloud").exists())
        self.assertFalse(SyncQueue.objects.filter(object_id=remote_id).exists())

    def test_simultaneous_local_and_remote_change_becomes_conflict(self):
        customer = Customer.objects.create(full_name="Conflito", phone="843333333")
        service = SyncService()
        service.client = FakeRemoteClient({
            "results": [{"model_label": "customers.Customer", "object_id": str(customer.id), "updated_at": timezone.now().isoformat(), "payload": {} }],
            "server_time": timezone.now().isoformat(),
        })
        result = service.pull_remote()
        self.assertEqual(result["conflicts"], 1)
        self.assertEqual(SyncQueue.objects.get(object_id=customer.id).status, SyncStatus.CONFLICT)

    def test_network_failure_uses_retry_backoff_not_conflict(self):
        customer = Customer.objects.create(full_name="Retry", phone="844444444")
        service = SyncService()
        service.client = FakeRemoteClient(error=requests.ConnectionError("offline"))
        result = service.sync_pending()
        item = SyncQueue.objects.get(object_id=customer.id)
        self.assertFalse(result["ok"])
        self.assertEqual(item.status, SyncStatus.PENDING)
        self.assertIsNotNone(item.next_attempt_at)

    def test_successful_reconnect_does_not_upload_same_record_twice(self):
        customer = Customer.objects.create(full_name="Idempotente", phone="845555555")
        client = FakeRemoteClient()
        service = SyncService()
        service.client = client
        first = service.sync_pending()
        second = service.sync_pending()
        self.assertTrue(first["ok"])
        self.assertTrue(second["ok"])
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(SyncQueue.objects.get(object_id=customer.id).status, SyncStatus.SYNCED)


class BackupTests(TestCase):
    def test_backup_has_checksum_and_rejects_tampering(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.sqlite3"
            with closing(sqlite3.connect(source)) as connection:
                connection.execute("CREATE TABLE sample (value TEXT)")
                connection.execute("INSERT INTO sample VALUES ('ok')")
                connection.commit()
            backup_dir = Path(directory) / "backups"
            backup_dir.mkdir()
            service = BackupService()
            service.backup_directory = lambda: backup_dir
            database = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": str(source)}}
            with patch("sync.backup.settings.DATABASES", database):
                manifest = service.create()
                backup = backup_dir / manifest["file"]
                backup.write_bytes(backup.read_bytes() + b"tampered")
                with self.assertRaises(ValueError):
                    service.restore(manifest["file"])


class ReplicationTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(email="sync@test.local", password="1122")
        self.api = APIClient()
        self.api.force_authenticate(self.admin)

    def push(self, instance, object_id=None, **changes):
        payload = {**serialize_instance(instance), **changes}
        return self.api.post("/api/sync/push/", {
            "model_label": instance._meta.label, "object_id": str(object_id or instance.pk), "payload": payload,
        }, format="json")

    def make_product(self, **extra):
        category = ProductCategory.objects.create(name="Bebidas", department="bar")
        return Product.objects.create(category=category, name="Água", sku="SYNC-1", sale_price="75", stock_quantity="10", **extra)

    def test_payload_uses_database_precision_and_utc(self):
        product = self.make_product()
        product.stock_quantity = Decimal("10.00") * Decimal("0.5000")
        payload = serialize_instance(product)
        self.assertEqual((payload["sale_price"], payload["stock_quantity"]), ("75.00", "5.00"))
        self.assertTrue(payload["created_at"].endswith("+00:00"))

    def test_pushed_movement_keeps_balances_and_does_not_move_stock_again(self):
        product = self.make_product()
        movement = StockMovement(product=product, movement_type="exit", quantity=Decimal("2"), stock_before=Decimal("10"), stock_after=Decimal("8"), created_by=self.admin)
        self.assertEqual(self.push(movement).status_code, 200)
        saved = StockMovement.objects.get(pk=movement.pk)
        product.refresh_from_db()
        self.assertEqual((saved.stock_before, saved.stock_after, saved.created_by), (Decimal("10"), Decimal("8"), self.admin))
        self.assertEqual(product.stock_quantity, Decimal("10"))

    def test_push_requires_superuser_and_reports_missing_relations(self):
        movement = StockMovement(product=Product(id=uuid4()), movement_type="exit", quantity=1)
        self.assertEqual(self.push(movement, product=str(uuid4())).status_code, 409)
        self.api.force_authenticate(User.objects.create_user(email="normal@test.local", password="1122"))
        self.assertEqual(self.push(movement).status_code, 403)

    def test_new_installation_links_to_cloud_records_and_cloud_wins(self):
        product = self.make_product()
        cloud_id = uuid4()
        service = SyncService()
        category_cloud_id = uuid4()
        now = timezone.now().isoformat()
        service.client = FakeRemoteClient({"server_time": now, "results": [
            {"model_label": "bar.ProductCategory", "object_id": str(category_cloud_id), "updated_at": now, "payload": serialize_instance(product.category)},
            {"model_label": "bar.Product", "object_id": str(cloud_id), "updated_at": now, "payload": {**serialize_instance(product), "category": str(category_cloud_id), "sale_price": "90.00"}},
        ]})
        result = service.pull_remote()
        self.assertEqual((result["downloaded"], result["deferred"]), (2, 0))
        product.refresh_from_db()
        self.assertEqual((product.remote_id, product.sale_price), (cloud_id, Decimal("90.00")))
        self.assertEqual(Product.objects.count(), 1)
        self.assertFalse(SyncQueue.objects.filter(object_id=product.pk).exists())

        product.sale_price = Decimal("95")
        product.save()
        target, payload = service._to_remote(SyncQueue.objects.get(object_id=product.pk))
        self.assertEqual((target, payload["category"]), (str(cloud_id), str(category_cloud_id)))

    def test_status_counts_conflicts_apart_from_pending(self):
        SyncQueue.objects.all().delete()
        for state in ("pending", "conflict", "failed"):
            SyncQueue.objects.create(model_label="bar.Product", object_id=uuid4(), action="update", payload={}, status=state)
        with patch("sync.services.RemoteAPIClient.is_online", return_value=False):
            result = SyncService().status()
        self.assertEqual((result["pending_count"], result["attention_count"]), (1, 2))

    def test_second_sync_waits_for_the_one_in_progress(self):
        with SyncService._running:
            result = SyncService().sync_pending()
        self.assertEqual(result["message"], "Já está uma sincronização em curso.")

    def test_user_ids_of_each_database_are_not_a_difference(self):
        local = {"department": "bar", "user": 2, "user__email": "egas@teste.local"}
        self.assertEqual(SyncService._comparable(local), SyncService._comparable({**local, "user": 7}))
        self.assertNotEqual(
            SyncService._comparable(local), SyncService._comparable({**local, "user__email": "outro@teste.local"}),
        )

    def test_echo_of_own_upload_is_not_a_conflict(self):
        customer = Customer.objects.create(full_name="Eco", phone="846666666")
        service = SyncService()
        service.client = FakeRemoteClient()
        service.sync_pending()
        echo = serialize_instance(customer)
        customer.notes = "nova alteração local"
        customer.save()
        now = timezone.now().isoformat()
        service.client = FakeRemoteClient({"server_time": now, "results": [
            {"model_label": "customers.Customer", "object_id": str(customer.pk), "updated_at": now, "payload": echo},
        ]})
        self.assertEqual(service.pull_remote()["conflicts"], 0)
        customer.refresh_from_db()
        self.assertEqual(customer.notes, "nova alteração local")

    def test_feed_accepts_timezone_offset_in_since(self):
        self.make_product()
        future = (timezone.now() + timedelta(minutes=1)).isoformat()
        response = self.api.get("/api/sync/feed/", {"since": future})
        self.assertEqual(response.data["results"], [])


class CloudUnreachableTests(TestCase):
    def test_status_without_cloud_answers_quickly(self):
        """Sem túnel para a cloud, a app continua local e não fica à espera."""
        started = time.monotonic()
        self.assertFalse(RemoteAPIClient(base_url="http://127.0.0.1:9/api").is_online())
        self.assertLess(time.monotonic() - started, 1.5)
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["api_online"])
