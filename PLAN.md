# OPUS delivery plan

## Project scope
OPUS is a local-first demonstrator for synthetic incident recording, operational unit registration, and human-directed dispatch tracking. It is not an intelligence-gathering, investigative, evidence-management, predictive-policing, surveillance, or automated decision system.

## Definition of done
- [x] Replace the initialization-only entry points with a usable application.
- [x] Implement incident intake, permitted status transitions, unit registration, and manual dispatch.
- [x] Persist records in SQLite with parameterized statements and transactional assignment.
- [x] Record application-level append-only audit events.
- [x] Validate inputs and reject invalid workflow transitions.
- [x] Provide a local-only JSON API and responsive dashboard.
- [x] Add unit, concurrency, and HTTP integration tests.
- [x] Enforce one active dispatch per unit at both application and SQLite levels.
- [x] Add an additive schema migration from version 1 to version 2.
- [x] Add regression coverage for database integrity and dispatch/resolution races.
- [x] Prevent incident resolution while active dispatches remain and keep the dashboard action consistent.
- [x] Reject Unicode control characters while allowing multiline descriptions.
- [x] Sanitize unsupported HTTP method responses and prevent duplicate form submissions.
- [x] Verify resolution stays blocked until every active dispatch for a multi-unit incident has ended.
- [x] Keep operator feedback truthful when a write succeeds but a dashboard refresh fails.
- [x] Add CI and complete setup, configuration, security, and troubleshooting documentation.
- [x] Restrict server binding to loopback because authentication and TLS are not implemented.
- [x] Add read-only SQLite integrity, foreign-key, schema, index, and audit-trigger diagnostics.
- [x] Add verified SQLite online backups with explicit overwrite protection.
- [x] Add stable cursor-based incident pagination with status and severity filters.
- [x] Add a schema-v3 severity index and additive migration regression tests.
- [x] Add dashboard pagination controls and JavaScript syntax validation in CI.
- [x] Add cursor-paginated audit history with validated record filters.
- [x] Add incident-specific audit timelines and dashboard History actions.
- [x] Add HTTP request correlation IDs and structured logs that exclude query strings and bodies.
- [x] Publish an OpenAPI 3.1 contract and add structural API contract tests.
- [x] Add static dashboard accessibility contract checks.
- [x] Add an opt-in synthetic SQLite pagination benchmark and severity-index query-plan test.
- [x] Inventory runtime/build dependencies and enforce the standard-library-only runtime policy.
- [ ] Complete independent security, privacy, accessibility, load, and operational validation before any live deployment.
- [ ] Implement identity, role-based access, encryption, protected backups, retention, and external tamper-evident audit controls before real data is allowed.

## Prioritized milestones
1. Baseline review and safety boundary.
2. Persistence, validation, incident lifecycle, unit roster, and transactional dispatch.
3. Operator dashboard and local API.
4. Deterministic tests covering validation, workflow, concurrency, and HTTP behaviour.
5. CI and delivery documentation.
6. Production-readiness gate: live use remains prohibited until all outstanding controls are independently implemented and validated.
