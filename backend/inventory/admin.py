from django.contrib import admin

from .models import ConfigurationBackup, Device, OperationLog


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("name", "ip_address", "device_type", "vendor", "reachability_status")
    list_filter = ("device_type", "reachability_status")
    search_fields = ("name", "ip_address", "vendor", "location")
    readonly_fields = ("created_at", "updated_at")


@admin.register(ConfigurationBackup)
class ConfigurationBackupAdmin(admin.ModelAdmin):
    list_display = ("id", "device", "backed_up_at", "checksum")
    list_select_related = ("device",)
    readonly_fields = ("backed_up_at", "checksum")


@admin.register(OperationLog)
class OperationLogAdmin(admin.ModelAdmin):
    list_display = ("operation_type", "status", "device", "message", "created_at")
    list_filter = ("operation_type", "status")
    list_select_related = ("device",)
    readonly_fields = ("created_at",)
