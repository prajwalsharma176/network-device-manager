from django.core.management.base import BaseCommand
from django.db import transaction

from inventory.models import Device, DeviceType


# RFC 5737 documentation addresses and invented device names.
DEMO_DEVICES = (
    ("192.0.2.10", "Demo Edge Router", DeviceType.ROUTER, "Cisco"),
    ("192.0.2.20", "Demo Access Switch", DeviceType.SWITCH, "Cisco"),
    ("198.51.100.10", "Demo Firewall", DeviceType.FIREWALL, "Fortinet"),
    ("203.0.113.10", "Demo Server", DeviceType.SERVER, "Generic"),
)


class Command(BaseCommand):
    help = "Create sample inventory rows using documentation IPv4 addresses."

    @transaction.atomic
    def handle(self, *args, **options):
        created_count = 0
        for ip_address, name, device_type, vendor in DEMO_DEVICES:
            _, created = Device.objects.get_or_create(
                ip_address=ip_address,
                defaults={
                    "name": name,
                    "device_type": device_type,
                    "vendor": vendor,
                    "location": "Demo Lab",
                },
            )
            created_count += int(created)
        self.stdout.write(self.style.SUCCESS(f"Created {created_count} sample device(s)."))
