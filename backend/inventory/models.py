from hashlib import sha256

from django.db import models
from django.db.models.lookups import Exact


class DeviceType(models.TextChoices):
    ROUTER = "router", "Router"
    SWITCH = "switch", "Switch"
    FIREWALL = "firewall", "Firewall"
    SERVER = "server", "Server"


class ReachabilityStatus(models.TextChoices):
    UNKNOWN = "unknown", "Unchecked"
    REACHABLE = "reachable", "Reachable"
    UNREACHABLE = "unreachable", "Unreachable"
    ERROR = "error", "Check error"


class OperationType(models.TextChoices):
    CREATE_DEVICE = "create_device", "Create device"
    UPDATE_DEVICE = "update_device", "Update device"
    DELETE_DEVICE = "delete_device", "Delete device"
    CHECK_CONNECTIVITY = "check_connectivity", "Check connectivity"
    RETRIEVE_SNMP = "retrieve_snmp", "Retrieve SNMP information"
    CREATE_BACKUP = "create_backup", "Create configuration backup"


class OperationStatus(models.TextChoices):
    SUCCESS = "success", "Success"
    FAILURE = "failure", "Failure"


class Device(models.Model):
    name = models.CharField(max_length=120)
    ip_address = models.GenericIPAddressField(protocol="IPv4", unique=True)
    device_type = models.CharField(max_length=16, choices=DeviceType.choices)
    vendor = models.CharField(max_length=80)
    location = models.CharField(max_length=120)
    reachability_status = models.CharField(
        max_length=16, choices=ReachabilityStatus.choices, default=ReachabilityStatus.UNKNOWN
    )
    last_checked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            # PostgreSQL's inet type accepts IPv6 and subnet masks by default.
            models.CheckConstraint(
                condition=Exact(
                    models.Func("ip_address", function="family", output_field=models.IntegerField()),
                    4,
                ) & Exact(
                    models.Func("ip_address", function="masklen", output_field=models.IntegerField()),
                    32,
                ),
                name="device_ip_is_ipv4_host",
            ),
            models.CheckConstraint(
                condition=models.Q(device_type__in=DeviceType.values), name="device_type_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(reachability_status__in=ReachabilityStatus.values),
                name="device_reachability_valid",
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.ip_address})"


class ConfigurationBackup(models.Model):
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="backups")
    content = models.TextField()
    checksum = models.CharField(max_length=64, editable=False)
    backed_up_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-backed_up_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(checksum__regex=r"^[0-9a-f]{64}$"),
                name="backup_checksum_is_sha256_hex",
            ),
        ]

    def __str__(self):
        return f"Configuration backup {self.pk} for device {self.device_id}"

    def _update_checksum(self):
        self.checksum = sha256(self.content.encode("utf-8")).hexdigest()

    def clean(self):
        if isinstance(self.content, str):
            self._update_checksum()

    def save(self, *, update_fields=None, **kwargs):
        # Hash the exact UTF-8 text that will be stored, including newlines.
        if update_fields is None or "content" in update_fields:
            self._update_checksum()
            if update_fields is not None:
                update_fields = {*update_fields, "checksum"}
        super().save(update_fields=update_fields, **kwargs)


class OperationLog(models.Model):
    device = models.ForeignKey(
        Device, on_delete=models.SET_NULL, related_name="operation_logs", null=True, blank=True
    )
    operation_type = models.CharField(max_length=24, choices=OperationType.choices)
    status = models.CharField(max_length=12, choices=OperationStatus.choices)
    message = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(operation_type__in=OperationType.values),
                name="operation_type_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=OperationStatus.values), name="operation_status_valid"
            ),
        ]

    def __str__(self):
        return f"{self.get_operation_type_display()} ({self.get_status_display()})"
