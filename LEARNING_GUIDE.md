# Learning guide

## From a Python object to a database record

Imagine the inventory as a cabinet with three drawers. The device drawer holds one card for each device. The backup drawer holds snapshots of a device's configuration, which can change over time. The log drawer holds short notes about what happened during an operation. One device can have many snapshots and many notes, so each snapshot and note gets its own row.

**Django** is the Python web framework that organizes this application. It provides database models, migrations, and the built-in Admin interface for authenticated staff. Django REST Framework is installed in the backend foundation for the JSON API in the next phase.

**PostgreSQL** is the database server that stores the actual rows. It enforces rules like unique device IP addresses. The Docker container runs the server, and a named Docker volume keeps its database files across restarts.

**Django ORM** stands for object-relational mapper. It translates model operations such as `Device.objects.filter(...)` into SQL, sends SQL to PostgreSQL through Psycopg, and turns returned rows into Python objects. A **model** describes a table's fields and relationships as a Python class. A **migration** is a versioned set of instructions for creating or changing tables. In this project, `makemigrations` produces those instructions from the model definitions and `migrate` applies them to the database.

On a new `Device` instance, `full_clean()` checks fields and model constraints. Calling `save()` then writes an `INSERT` and fills in the generated ID. If you change and save that instance, Django normally writes an `UPDATE`. `save()` by itself skips `full_clean()`, so PostgreSQL also enforces unique IPv4 host addresses and supported choice values. Django Admin runs model validation through its forms.

```python
from inventory.models import Device, DeviceType

device = Device(
    name="Practice Router",
    ip_address="192.0.2.99",
    device_type=DeviceType.ROUTER,
    vendor="Cisco",
    location="Demo Lab",
)
device.full_clean()
device.save()
```

This is a simplified version of the insert. It assumes the practice address is unused.

```sql
INSERT INTO inventory_device
    (name, ip_address, device_type, vendor, location, reachability_status, created_at, updated_at)
VALUES
    ('Practice Router', '192.0.2.99', 'router', 'Cisco', 'Demo Lab', 'unknown', now(), now())
RETURNING id;
```

## Keys, joins, and the three inventory tables

A **primary key** is a row's unique ID. A **foreign key** stores the ID of a row in another table. In Python, use `backup.device` to work with the related device. In PostgreSQL, the link lives in the backup's `device_id` column. An ID can remain stable even when the device name or address changes.

| Table | Why it exists |
| --- | --- |
| `inventory_device` | Holds the current inventory, status, and timestamps. PostgreSQL's `inet` type stores IP addresses. A `UNIQUE` constraint enforces one record per address, and a check requires IPv4 with a 32-bit host mask. |
| `inventory_configurationbackup` | Holds dated copies of configuration text. A model save computes a SHA-256 digest from the exact UTF-8 content. Matching hashes provide a fast check for identical snapshots. Django removes associated backups when a device is deleted through the ORM. |
| `inventory_operationlog` | Holds an operation type, result, time, and short message. Django preserves the log when the device is deleted through the ORM by clearing its foreign key. |

Reading the device table corresponds to `Device.objects.values("name", "ip_address", "reachability_status")`.

```sql
SELECT name, ip_address, reachability_status
FROM inventory_device
ORDER BY name, id;
```

A `JOIN` matches two tables by key. This query shows backup metadata alongside the device name, similar to using `ConfigurationBackup.objects.select_related("device")` in Django.

```sql
SELECT d.name, b.backed_up_at, b.checksum
FROM inventory_configurationbackup AS b
JOIN inventory_device AS d ON d.id = b.device_id
ORDER BY b.backed_up_at DESC;
```

A `LEFT JOIN` keeps every row from the table on its left. It can still show a log after the associated device has been deleted and the device ID is null.

```sql
SELECT l.created_at, l.operation_type, l.status, l.message, d.name AS device_name
FROM inventory_operationlog AS l
LEFT JOIN inventory_device AS d ON d.id = l.device_id
ORDER BY l.created_at DESC;
```

## Run the Phase 2 foundation locally

From the repository root, use the Python version in `.python-version` and make sure Docker Desktop is running. Copy `.env.example` to `.env` if you do not already have one. Set a unique `DJANGO_SECRET_KEY` and `POSTGRES_PASSWORD` there. Keep the file local. `openssl rand -hex 32` can generate a different value for each secret.

```sh
uv venv --python 3.13.18 .venv
uv pip sync --python .venv/bin/python requirements.txt

lsof -nP -iTCP:54329 -sTCP:LISTEN
docker compose config --quiet
docker compose up -d --wait db

set -a
source ./.env
set +a
.venv/bin/python backend/manage.py migrate
.venv/bin/python backend/manage.py seed_demo
.venv/bin/python backend/manage.py check --database default
.venv/bin/python backend/manage.py test inventory.tests --verbosity 2
```

If the port check reports a listener belonging to another project, choose a free `POSTGRES_PORT` in `.env` before starting this database. The seed command creates synthetic router, switch, firewall, and server records with documentation addresses. Rerunning it preserves existing rows. Tests use a separate temporary PostgreSQL database created by Django.

To use Django Admin, create a local superuser and start the development server. Open `http://127.0.0.1:8000/admin/` in a browser and sign in.

```sh
.venv/bin/python backend/manage.py createsuperuser
DJANGO_DEBUG=1 .venv/bin/python backend/manage.py runserver 127.0.0.1:8000
```

The three application tables are available in Admin. Phase 2 seeds device rows only. Configuration backup and log rows can be created in Admin for practice with synthetic content. Future device services will populate those tables on demand. Update backup content through a model save or Django Admin so the digest is recomputed. Bulk updates and direct SQL bypass that model behavior. This setup is a local educational prototype.
