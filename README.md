# OPUS — Unified Police Operations Intelligence System

OPUS is a local-first demonstrator for incident intake, a basic operational unit roster, and human-directed dispatch tracking. It provides a small JSON API, a responsive browser dashboard, SQLite persistence, workflow validation, and application audit events.

> **Demonstration only.** Use synthetic, non-identifying data. Do not enter personal data, protected case information, evidence, intelligence holdings, or live operational details. OPUS is not approved for real police operations and must not be exposed to a network.

## Scope and operating principles

- Operators record incidents and choose status changes.
- Operators register units and manually select an available unit for a dispatch.
- The application enforces basic workflow rules and records state changes.
- The system does not rank people, predict crime, score suspects, identify faces, monitor individuals, recommend enforcement action, or automatically select/dispatch units.
- It is not a records-management system, evidence-management system, computer-aided dispatch replacement, or intelligence platform for live holdings.

## Features

- Incident intake with severity, location reference, and bounded description fields.
- Controlled lifecycle: `reported → acknowledged → dispatched → resolved → closed` (with limited direct closure from earlier states).
- Unit roster with `patrol`, `traffic`, `investigation`, `command`, and `support` categories, including an interactive status filter.
- Manual dispatch lifecycle: `assigned → en_route → on_scene → completed`, with cancellation before completion.
- Atomic dispatch assignment to prevent the same unit being assigned to concurrent incidents.
- Incident resolution is blocked until every active dispatch is completed or cancelled.
- The dashboard preserves successful-write feedback when a subsequent data refresh fails.
- SQLite storage, parameterized SQL, database constraints, a partial unique index preventing multiple active dispatches per unit, and append-only application audit entries.
- Loopback-only HTTP API and mobile-responsive browser interface.
- Responsive dashboard with a persisted accessible light/dark theme and refreshed visual hierarchy.
- Live incident, unit, and dispatch lifecycle distributions, visible API connectivity/last-sync state, and visibility-aware 30-second refresh.
- Accessible unit-status filtering and reset-aware character counters for bounded incident, unit, and dispatch-note fields.
- Strict JSON request decoding rejects duplicate object keys, non-standard or non-finite numbers, invalid Unicode scalar values, and pathological nesting.
- Cursor-paginated incident register with status and severity filters.
- Indexed dispatch history with lifecycle-status filtering and stable cursor pagination in the dashboard and API.
- Read-only SQLite integrity diagnostics, verified online backups, and verified backup recovery to a separate destination.
- Paginated audit history with record filters and incident-specific event timelines.
- Per-request correlation identifiers and structured HTTP request logs that omit query strings and bodies.
- Machine-readable OpenAPI 3.1 contract covering all supported API routes.
- Dashboard accessibility contract tests for labels, landmarks, navigation, and table semantics.
- An opt-in synthetic SQLite pagination benchmark and automated index query-plan regression check.
- Automated enforcement of the zero-third-party-runtime dependency policy.
- No third-party Python runtime dependencies or external browser assets.

See [docs/UI_UX_GUIDE.md](docs/UI_UX_GUIDE.md) for theme behavior, accessibility semantics, and interface guidance, and [docs/DASHBOARD_INTERACTION_MODEL.md](docs/DASHBOARD_INTERACTION_MODEL.md) for live data-refresh behavior.

## Requirements

- Python 3.11 or newer.
- No third-party Python packages are required.

The tested local environment for this release is Python 3.13.5, CMake is no longer required, and the C++ initialization-only scaffold has been removed in favour of one supported Python runtime.

## Quick start

From the repository root:

```bash
python -m opus
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080). The SQLite database is created at `data/opus.sqlite3` on first run.

The legacy script entry point remains available:

```bash
python main.py
```

## Configuration

| Setting | Default | Description |
| --- | --- | --- |
| `--host` | `127.0.0.1` | Loopback address only. Non-loopback binds are rejected. |
| `--port` | `8080` | Local HTTP port, from 1 to 65535. |
| `--db` | `data/opus.sqlite3` | SQLite database path. |
| `OPUS_DB_PATH` | unset | Optional database path used when `--db` is omitted. |

Example:

```bash
python -m opus --host 127.0.0.1 --port 8081 --db ./data/demo.sqlite3
```

PowerShell example:

```powershell
$env:OPUS_DB_PATH = ".\data\demo.sqlite3"
python -m opus
```

`.env.example` documents the optional variable. The application does not automatically load `.env` files; set the environment variable in the shell or pass `--db`.

## Dashboard workflow

1. Register one or more units using non-personal identifiers such as `PATROL-01`.
2. Record a synthetic incident with a short category, severity, non-identifying location reference, and description.
3. Acknowledge the incident using its action in the incident register.
4. Select the acknowledged incident and an available unit in the manual assignment form.
5. Advance the dispatch status as the simulated activity progresses, or cancel an active dispatch. Completing or cancelling a dispatch releases the unit.
6. Resolve and close the incident when appropriate. Review paginated audit history, filter by record type or identifier, or use an incident's History action to inspect its event timeline.

All operational choices remain with the human operator. The dashboard is not a decision-support or risk-scoring engine.

## HTTP API

All endpoints are served from the same local origin. Request bodies must be strict UTF-8 JSON objects and must not exceed 64 KiB. Duplicate object member names, non-standard `NaN`/`Infinity` tokens, floating-point overflow, invalid Unicode scalar values, and parser-depth failures are rejected as HTTP 400 responses. Responses include an X-Request-ID header for troubleshooting correlation.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Health check |
| `GET` | `/api/summary` | Aggregate incident, unit, and dispatch lifecycle counts |
| `GET` | `/api/incidents` | List incidents; optional `?status=reported` filter |
| `GET` | `/api/incidents/page` | Cursor-paginated incidents; optional status, severity, limit (1–100), and opaque cursor filters |
| `POST` | `/api/incidents` | Create an incident |
| `PATCH` | `/api/incidents/{id}/status` | Advance incident status |
| `GET` | `/api/units` | List units; optional `?status=available` filter |
| `POST` | `/api/units` | Register a unit |
| `PATCH` | `/api/units/{id}/status` | Mark a non-assigned unit available or out of service |
| `GET` | `/api/dispatches` | Legacy dispatch list, capped at 500 records |
| `GET` | `/api/dispatches/page` | Cursor-paginated dispatch history; optional lifecycle status, limit (1–100), and opaque cursor |
| `POST` | `/api/incidents/{id}/dispatch` | Assign an available unit to an acknowledged incident |
| `PATCH` | `/api/dispatches/{id}/status` | Advance or cancel a dispatch |
| `GET` | `/api/audit?limit=50` | Read recent audit events (1–500) |
| `GET` | `/api/audit/page` | Cursor-paginated audit events; optional `entity_type`, `entity_id`, `limit` (1–100), and opaque cursor |
| `GET` | `/api/incidents/{id}/audit` | Cursor-paginated event history for one existing incident |

Incident creation example:

```json
{
  "kind": "Traffic collision",
  "severity": "medium",
  "description": "Synthetic multi-vehicle collision report.",
  "location": "DEMO-SECTOR-04"
}
```

Unit registration example:

```json
{
  "name": "PATROL-01",
  "unit_type": "patrol"
}
```

## API contract

The machine-readable OpenAPI 3.1 specification is available at [docs/openapi.json](docs/openapi.json). It documents the local-only API server, supported routes, request schemas, pagination parameters, error responses, and X-Request-ID response header. Structural contract checks run as part of the standard unittest suite.

The runtime dependency inventory and package-introduction policy are recorded in [docs/SOFTWARE_INVENTORY.md](docs/SOFTWARE_INVENTORY.md). The test suite guards the application against introducing an undeclared third-party Python runtime import or external browser asset.

## Performance validation

Run an opt-in benchmark against a temporary database populated with synthetic incidents:

    python scripts/benchmark_store.py --records 500 --iterations 40 --page-size 25

The command reports median and p95 query latency and verifies the severity pagination index is used. It does not establish production capacity or an operational service-level objective. See [docs/PERFORMANCE.md](docs/PERFORMANCE.md).

## Database maintenance and recovery

Check database integrity, schema compatibility, required indexes, and foreign-key consistency:

    python -m opus.maintenance --db data/opus.sqlite3 check

Create an online backup and verify it before publishing the file:

    python -m opus.maintenance --db data/opus.sqlite3 backup ./backups/opus-backup.sqlite3

Restore a verified backup to a separate recovery database:

    python -m opus.maintenance --db ./backups/opus-backup.sqlite3 restore ./recovery/opus-restored.sqlite3

The restore command validates the source and the copied destination, compares row counts, and publishes the restored database only after verification. Backup and restore results include a SHA-256 digest of the published database artifact for independent byte-integrity comparison. A digest is not a digital signature or proof of authenticity. The restore command never modifies the source backup. Existing destinations are protected unless `--overwrite` is explicitly supplied. Stop the application before replacing any database file that it may be using. Prefer a separate recovery path for exercises. Backups and restored databases are plaintext and must remain outside the Git working tree. See [docs/OPERATIONS.md](docs/OPERATIONS.md).

## Tests and local verification

Install the pinned development-only quality tools, then run the same checks used by CI:

```bash
python -m pip install -r requirements-dev.txt
python -m compileall -q opus tests main.py
python -m bandit -r opus scripts --severity-level medium --confidence-level medium
python -m coverage run --branch -m unittest discover -s tests -v
python -m coverage report --show-missing --fail-under=70
```

The development requirements are not needed to run OPUS. The application remains
standard-library-only. CI enforces a 70% combined statement/branch coverage
threshold for the `opus` package and runs Bandit against application and
repository scripts. See [docs/QUALITY_GATES.md](docs/QUALITY_GATES.md).

The tests cover dispatch history status filters and stable cursor pages, schema-v4 migration and dispatch index plans, domain validation (including Unicode control characters), state transitions, single- and multi-unit active-dispatch resolution guards, dispatch/resolution race handling, active-assignment database constraints and schema migration, dispatch lifecycle, duplicate units, SQL parameterization, append-only audit guards, concurrent unit assignment, HTTP headers, safe handling of unsupported methods and nested routes, API integration, oversized requests, strict JSON decoding, duplicate-key and non-finite-number rejection, deep-nesting handling, loopback-only binding, database integrity checks, verified backups, and verified backup recovery.

## Architecture

```text
Browser dashboard (vanilla HTML/CSS/JavaScript)
                 |
          Same-origin JSON API
                 |
       Python standard-library HTTP server
                 |
      OPUS domain and workflow validation
                 |
            SQLite database
      incidents / units / dispatches / audit
```

- `opus/server.py`: local HTTP server, API routes, request limits, and security headers.
- `opus/store.py`: SQLite schema v4, transactions, indexed incident and dispatch pagination, data access, dispatch integrity, paginated audit history, and audit writes.
- `opus/pagination.py`: validated opaque keyset-pagination cursors for incident and audit records.
- `opus/maintenance.py`: read-only database diagnostics, verified SQLite backups, and verified backup recovery.
- `docs/OBSERVABILITY.md`: request correlation, structured logging fields, and privacy boundaries.
- `docs/openapi.json`: OpenAPI 3.1 API contract.
- `docs/SOFTWARE_INVENTORY.md`: runtime dependency inventory and dependency introduction policy.
- `tests/test_dependency_policy.py`: automated runtime import and external browser origin policy checks.
- `tests/test_openapi.py`: API contract structure and route inventory checks.
- `tests/test_frontend_accessibility.py`: static dashboard accessibility contract checks.
- `scripts/benchmark_store.py`: opt-in synthetic SQLite pagination benchmark.
- `opus/validation.py`: bounded input validation and permitted state transitions.
- `opus/static/`: dependency-free responsive dashboard.
- `tests/`: unit, HTTP integration, incident/audit pagination, and database maintenance tests.

## Deployment

The supported runtime is local-only. Start it in a user-controlled environment using `python -m opus`. The service intentionally rejects non-loopback bind addresses because it does not implement authentication, authorization, or TLS.

There is no public hosted URL or cloud deployment configured. Do not put this demonstrator behind a public reverse proxy or expose port 8080 to another machine. A production deployment requires the controls listed in [SECURITY.md](SECURITY.md), followed by independent agency acceptance and testing.

## Data and audit notes

- The default database lives under `data/`, which is ignored by Git.
- The database is plaintext. Treat it as disposable synthetic demo data.
- Application audit events are append-only through SQLite triggers, but a database owner can still modify the database file directly. This is not tamper-proof audit storage.
- HTTP request logs carry correlation IDs and omit query parameters and request bodies; they are local logs, not a protected audit service.
- No record deletion endpoint is provided. For test resets, stop the application and remove only the local demo database file.

## Troubleshooting

**Port 8080 is already in use**

```bash
python -m opus --port 8081
```

**Python cannot find the `opus` package**

Run the command from the repository root, where the `opus/` directory is located.

**Database cannot be opened**

Check that the current user can write to the parent directory of the path passed with `--db`. Do not place the database in a shared or public directory.

**The dashboard shows an API error**

Check the terminal where OPUS is running, confirm that the page was opened from `http://127.0.0.1:8080`, and use the Refresh data button. The API does not enable cross-origin access.

**A state change is rejected**

The workflow deliberately blocks skipped or backward transitions and prevents assignment of units that are not available. Follow the next allowed action shown in the dashboard.

## Security and production readiness

Read [SECURITY.md](SECURITY.md) before running the application. This project is a software demonstrator, not a production-ready police platform. Authentication, role-based access control, multi-tenant isolation, encryption at rest, TLS, key management, protected backups, external tamper-evident audit, retention controls, privacy/legal review, independent security testing, load testing, and formal agency approval remain outstanding. Do not use real police data until those requirements have been designed, implemented, and validated.
