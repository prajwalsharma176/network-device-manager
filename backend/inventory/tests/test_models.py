from hashlib import sha256

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.test import TestCase
from django.urls import reverse

from inventory.models import (
    ConfigurationBackup,
    Device,
    DeviceType,
    OperationLog,
    OperationStatus,
    OperationType,
    ReachabilityStatus,
)


def make_device(ip_address="192.0.2.1"):
    return Device(
        name="Demo Router",
        ip_address=ip_address,
        device_type=DeviceType.ROUTER,
        vendor="Cisco",
        location="Demo Lab",
    )


class DeviceTests(TestCase):
    def test_valid_ipv4_persists_with_default_status_and_timestamps(self):
        device = make_device()
        device.full_clean()
        device.save()
        device.refresh_from_db()

        self.assertEqual(device.ip_address, "192.0.2.1")
        self.assertEqual(device.reachability_status, ReachabilityStatus.UNKNOWN)
        self.assertIsNone(device.last_checked_at)
        self.assertIsNotNone(device.created_at)
        self.assertGreaterEqual(device.updated_at, device.created_at)

    def test_invalid_addresses_fail_model_validation(self):
        for address in ("192.0.2.256", "2001:db8::1", "192.0.2.1/24", "router.example"):
            with self.subTest(address=address), self.assertRaises(ValidationError) as error:
                make_device(address).full_clean()
            self.assertIn("ip_address", error.exception.message_dict)

    def test_postgresql_rejects_non_ipv4_host_addresses(self):
        # A direct SQL write bypasses Django's validators, so test the database check itself.
        device = make_device()
        device.save()

        for address in ("2001:db8::1", "192.0.2.1/24"):
            with self.subTest(address=address), self.assertRaises(IntegrityError):
                with transaction.atomic(), connection.cursor() as cursor:
                    cursor.execute(
                        "UPDATE inventory_device SET ip_address = %s WHERE id = %s",
                        [address, device.pk],
                    )

    def test_duplicate_ip_has_field_validation_error(self):
        make_device().save()
        with self.assertRaises(ValidationError) as error:
            make_device().full_clean()
        self.assertEqual(error.exception.error_dict["ip_address"][0].code, "unique")

    def test_postgresql_rejects_duplicate_ip_without_model_validation(self):
        make_device().save()
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_device().save()
        self.assertEqual(Device.objects.count(), 1)

    def test_postgresql_rejects_unrecognized_device_type(self):
        device = make_device()
        device.device_type = "printer"
        with self.assertRaises(IntegrityError), transaction.atomic():
            device.save()


class RelationshipTests(TestCase):
    def setUp(self):
        self.device = make_device()
        self.device.save()

    def test_backup_stores_timestamp_and_checksum_and_is_linked_to_device(self):
        content = "! Synthetic configuration\nhostname Démo\n"
        backup = ConfigurationBackup(device=self.device, content=content)
        backup.full_clean()
        backup.save()
        stored = self.device.backups.get()

        self.assertEqual(stored.device, self.device)
        self.assertEqual(stored.content, content)
        self.assertEqual(stored.checksum, sha256(content.encode("utf-8")).hexdigest())
        self.assertIsNotNone(stored.backed_up_at)

    def test_partial_content_update_updates_checksum(self):
        backup = self.device.backups.create(content="hostname demo-before\n")
        previous_digest = backup.checksum
        backup.content = "hostname demo-after\n"
        backup.save(update_fields={"content"})
        backup.refresh_from_db()

        self.assertNotEqual(backup.checksum, previous_digest)
        self.assertEqual(backup.checksum, sha256(backup.content.encode("utf-8")).hexdigest())

    def test_deleting_device_removes_backups_and_preserves_log(self):
        backup = self.device.backups.create(content="hostname demo-router\n")
        log = self.device.operation_logs.create(
            operation_type=OperationType.CREATE_BACKUP,
            status=OperationStatus.SUCCESS,
            message="Synthetic backup created.",
        )
        self.assertEqual(self.device.operation_logs.get(), log)
        self.device.delete()

        self.assertFalse(ConfigurationBackup.objects.filter(pk=backup.pk).exists())
        self.assertIsNone(OperationLog.objects.get(pk=log.pk).device_id)

    def test_postgresql_rejects_a_backup_for_a_missing_device(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            ConfigurationBackup.objects.create(device_id=self.device.pk + 1000, content="! Demo\n")
            # Django's PostgreSQL foreign keys are deferred until the end of a transaction.
            connection.check_constraints()


class InventoryAdminTests(TestCase):
    def test_superuser_can_open_all_three_inventory_admin_lists(self):
        user = get_user_model().objects.create_superuser(username="test-admin")
        self.client.force_login(user)
        for model in ("device", "configurationbackup", "operationlog"):
            with self.subTest(model=model):
                response = self.client.get(reverse(f"admin:inventory_{model}_changelist"))
                self.assertEqual(response.status_code, 200)
