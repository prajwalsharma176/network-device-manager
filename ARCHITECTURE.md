# Network Device Manager

Phase 1 architecture proposal · 3 December 2026

## How the application fits together

Think of the Angular dashboard as a front desk, Django as the staff behind it, and PostgreSQL as the filing cabinet. The browser asks Django to list devices, check a device, or compare two backups. Django validates the request, does the work, and returns JSON. PostgreSQL keeps records across application restarts.

The backend is a modular monolith. One Django application owns the API, network operations, and database access. Small Python service classes keep protocol details out of the API views and give tests a place to substitute simulated responses. Angular runs separately during development and calls relative `/api/` URLs through its development proxy. Docker Compose runs PostgreSQL with a named volume. The frontend, backend, and published database port bind to loopback.

```mermaid
flowchart LR
    Browser[Angular dashboard] -->|HTTP and JSON via development proxy| API
    subgraph Django backend
        API[Django REST Framework views and serializers]
        Services[Ping, configuration backup, and SNMP services]
        ORM[Django models and ORM]
        API --> Services
        API --> ORM
    end
    ORM -->|SQL via Psycopg| DB[(PostgreSQL)]
    Services -->|Default mode| Demo[Simulated responses and sample configurations]
    Services -->|Explicitly enabled and approved device only| Network[ICMP, Cisco IOS SSH, or SNMP GET]
```

For example, clicking **Check connectivity** sends a `POST` for one saved device. Django retrieves the device, calls `PingService`, saves the result and time along with an operation log, and returns the status for Angular to display. A missing echo reply may reflect ICMP filtering or packet loss. An execution failure gets a separate error status so a missing ping executable cannot look like a failed device.

## Data to store

| Model | Main fields and relationships |
| --- | --- |
| `Device` | Primary key, name, unique IPv4 address, device type (router, switch, firewall, server), vendor, location, reachability status, last checked time and source, created time, updated time |
| `ConfigurationBackup` | Primary key, foreign key to `Device`, capture time, captured IPv4 address, source (simulated or live), configuration text, SHA-256 digest |
| `OperationLog` | Primary key, optional foreign key to `Device`, time, action, outcome, source where applicable, and a brief safe summary |

The API will validate IPv4 addresses and report duplicate addresses as a field error. A database uniqueness constraint will protect the same rule if two requests arrive together. A primary key identifies one row. A foreign key links a backup or log to a device. A SQL join uses that link to retrieve related data, such as backups with device names. Django models and querysets produce the SQL for PostgreSQL through Psycopg.

A device starts unchecked. Editing its IP clears the previous reachability result. Deleting a device also deletes its backups. Logs can outlive the device by clearing their foreign key. Log summaries will omit credentials and configuration text.

## Proposed API

| Method and route | Intended response |
| --- | --- |
| `GET /api/devices/` | `200` with the device inventory |
| `POST /api/devices/` | `201` with the created device |
| `GET /api/devices/{id}/` | `200` with one device |
| `PATCH /api/devices/{id}/` | `200` with the updated device |
| `DELETE /api/devices/{id}/` | `204` |
| `POST /api/devices/{id}/check-connectivity/` | `200` for a completed check, including no reply |
| `POST /api/devices/{id}/snmp/` | `200` with system description, name, uptime, and source |
| `POST /api/devices/{id}/backups/` | `201` with metadata for the captured configuration |
| `GET /api/devices/{id}/backups/` | `200` with timestamped backup metadata |
| `GET /api/devices/{id}/backups/compare/?from={backupId}&to={backupId}` | `200` with change status and line differences for two backups of the same device |

The API will return `400` for invalid requests, `404` for missing or out-of-scope records, and `403` when live operations are disabled or the target lacks operator approval. Execution and protocol failures will have explicit error responses with safe messages. Operations that start a device request use `POST` because they also write logs. Comparison reads stored data and uses `GET`.

## Demo and live operation

- Demo mode will be the default. The `seed_demo` command will create example devices using documentation IPv4 ranges. Device actions will return clearly labelled simulated results and will never open a device connection in demo mode.
- Live actions will require the operator to enable live mode and explicitly approve the target IP in local environment settings. Each action will be initiated for a single saved device. Credentials will come from environment variables and the development app will remain local.
- `PingService` will call the system ping executable with a validated IPv4 argument, no shell, and a bounded timeout. It will handle macOS and Linux invocation and distinguish an unanswered echo request from an execution failure.
- `ConfigurationBackupService` will support read-only Cisco IOS running configuration retrieval with Netmiko and SSH host key verification. It will save timestamped snapshots, use SHA-256 to check for identical text, and use `difflib` to show added and removed lines. The same stored text will be hashed and compared. Captured configurations can contain sensitive material, so the repository will carry only synthetic samples.
- `SNMPService` will request only three standard system fields. It will support SNMPv2c and target SNMPv3 `authPriv` for authentication and encryption. Tests will mock the transport for each supported version. The docs will distinguish mocked behavior from any later authorized hardware testing.

## Proposed dependency pins

The versions below were checked against published compatibility ranges or release metadata. The install and lockfile checks belong to the implementation phases.

| Component | Proposed pin | Reason and source |
| --- | --- | --- |
| Python | `3.13.18` | Available locally through `uv` and supported by Django 5.2. [Python release](https://www.python.org/downloads/release/python-31318/) · [Django Python support](https://docs.djangoproject.com/en/5.2/releases/5.2/) |
| Django | `5.2.20` | Patched release on the Django 5.2 LTS line. [Django release notes](https://docs.djangoproject.com/en/dev/releases/5.2.20/) |
| Django REST Framework | `3.17.2` | Serializers and HTTP views for the JSON API. [DRF release notes](https://www.django-rest-framework.org/community/release-notes/#3172) |
| Psycopg | `psycopg[binary]==3.3.9` | PostgreSQL driver with a CPython 3.13 Apple Silicon wheel. [Django database requirements](https://docs.djangoproject.com/en/5.2/ref/databases/#postgresql-notes) · [Psycopg wheel](https://pypi.org/project/psycopg-binary/3.3.9/#files) |
| PostgreSQL | `postgres:17.12-bookworm` | Supported major version and versioned official Compose image. [PostgreSQL support](https://www.postgresql.org/support/versioning/) · [Official image tags](https://hub.docker.com/_/postgres/tags?name=17.12-bookworm) |
| Netmiko | `4.8.0` | Cisco IOS SSH adapter. [Netmiko release](https://pypi.org/project/netmiko/4.8.0/) |
| PySNMP and cryptography | `7.1.34` and `51.0.0` | SNMP manager and encryption support for v3 privacy. [PySNMP release](https://pypi.org/project/pysnmp/7.1.34/) · [PySNMP encryption requirements](https://docs.lextudio.com/pysnmp/v7.1/download) · [cryptography release](https://pypi.org/project/cryptography/51.0.0/) |
| Node.js and npm | `24.22.2` and `11.19.1` | Installed locally. The Node version meets Angular 22's `24.x` compatibility range. [Angular compatibility](https://angular.dev/reference/versions) |
| Angular and CLI | Framework `22.3.2`, CLI/build tools `22.3.0` | Same major and minor on the supported Angular 22 line. [Angular releases](https://github.com/angular/angular/releases) · [CLI release](https://github.com/angular/angular-cli/releases/tag/v22.3.0) |
| TypeScript and RxJS | `6.0.3` and `7.8.2` | Inside Angular 22's declared compatibility ranges. [Angular compatibility](https://angular.dev/reference/versions) · [TypeScript release](https://github.com/microsoft/TypeScript/releases/tag/v6.0.3) · [RxJS release](https://github.com/ReactiveX/rxjs/releases/tag/7.8.2) |

`requirements.txt` will record verified Python pins. The frontend will use exact direct dependency pins and a committed `package-lock.json` for `npm ci`. The project will document the runtime versions and configure PostgreSQL in `docker-compose.yml`.

## Proposed folder structure

```text
network-device-manager/
├── backend/
│   ├── manage.py
│   ├── config/                     # Django settings and URL entry point
│   └── inventory/
│       ├── models.py               # Devices, backups, and logs
│       ├── serializers.py          # JSON validation and representation
│       ├── views.py                # REST endpoints
│       ├── services/               # Ping, SSH backup, and SNMP
│       ├── management/commands/    # seed_demo
│       ├── fixtures/               # Synthetic configuration samples
│       ├── migrations/             # Database schema history
│       └── tests/                  # Django API tests and mocked service tests
├── frontend/
│   ├── src/app/                    # Dashboard, forms, history, diff, and API client
│   ├── proxy.conf.json
│   ├── package.json
│   └── package-lock.json
├── docs/screenshots/
├── .env.example
├── .gitignore
├── requirements.txt
├── docker-compose.yml
├── README.md
├── ARCHITECTURE.md
├── INTERVIEW_GUIDE.md
└── LEARNING_GUIDE.md
```

## Implementation and verification plan

| Phase | Deliverable and check before requesting approval |
| --- | --- |
| 1 | Inspect tooling, review published compatibility, and commit the architecture proposal. |
| 2 | Create the Django project, local environment template, ignore rules, PostgreSQL Compose service, relational models, and migrations. Verify PostgreSQL readiness, migration, and persistence after a restart. |
| 3 | Implement inventory CRUD, serializers, and API errors. Exercise create, retrieve, update, and delete, plus invalid IPv4 and duplicate IPv4 cases against PostgreSQL. |
| 4 | Implement the three service classes and management endpoints. Mock subprocess, Netmiko, and PySNMP interactions to check success, failure, timeouts, and backup comparison without hardware. |
| 5 | Build the responsive Angular dashboard with black, white, and blue styling, forms, actions, backup history, line differences, and loading and error states. Verify the frontend compiles. |
| 6 | Connect Angular to Django through the proxy, add `seed_demo`, and label simulated responses. Walk through inventory, ping, SNMP, two backups, and the resulting diff in the browser. |
| 7 | Run the full Django test suite on PostgreSQL, build Angular from its lockfile, and verify the local application end to end. Record exact results and any gaps. |
| 8 | Write the README and both learning guides, capture screenshots from the running demo, and check Git status, ignored files, credentials, sanitized demo data, and documentation. Verify the full test suite and prepare three evidence-based resume bullets. |

Each phase ends with a verified local commit, a short report, five interview questions, and an approval pause. A GitHub repository and push require separate explicit approval.
