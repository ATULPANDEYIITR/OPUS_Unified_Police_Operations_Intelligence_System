# OPUS development roadmap

Updated: 2026-12-29  
Scope: local-first synthetic-data workflow demonstrator

## Guiding constraints

- Preserve the existing Python standard-library, SQLite, and vanilla browser stack unless a measured requirement justifies a change.
- Keep all incident and unit choices human-directed.
- Do not introduce suspect or person-level risk scores, predictive enforcement, facial recognition, individual surveillance, or automatic dispatch.
- Keep the current server loopback-only and synthetic-data-only.
- Do not imply production readiness until the release gates in SECURITY.md have been independently satisfied.
- Treat PR #1's aggregate analytics and CSV work as a separate pending stream; do not duplicate or merge it automatically.

## Prioritized opportunities

| # | Area | Opportunity | Priority | Status |
|---:|---|---|---|---|
| 1 | API | Stable cursor-based incident pagination | High | Implemented |
| 2 | API | Status and severity filtering | High | Implemented |
| 3 | Database | Read-only integrity and foreign-key diagnostics | High | Implemented |
| 4 | Database | Verified SQLite online backup utility | High | Implemented |
| 5 | Operations | Backup verification CLI and recovery exercise guide | High | Implemented |
| 6 | Database | Indexes aligned with common incident filters | High | Implemented |
| 7 | Audit | Paginated audit history | High | Implemented |
| 8 | Audit | Per-incident audit timeline | High | Implemented |
| 9 | Observability | Structured request logs | High | Implemented |
| 10 | Observability | Request correlation identifiers | High | Implemented |
| 11 | API | Formal OpenAPI 3.1 contract | High | Implemented |
| 12 | Database | Dedicated migration modules and migration tests | High | Planned |
| 13 | Security | Additional malformed-input and boundary regression tests | High | Planned |
| 14 | CI | Coverage reporting without runtime dependencies | High | Planned |
| 15 | CI | Security scanning suited to the standard-library stack | High | Planned |
| 16 | Frontend | Accessibility checks for keyboard and screen-reader flows | Medium | Implemented |
| 17 | API | Dispatch status and history filters | Medium | Implemented in dispatch-history branch |
| 18 | Reporting | Aggregate operational reporting | Medium | Pending PR #1 |
| 19 | Reporting | Safe CSV exports with formula neutralization | Medium | Pending PR #1 |
| 20 | Data quality | Export consistency and redaction validation | Medium | Planned |
| 21 | Configuration | Centralized configuration validation | Medium | Planned |
| 22 | Errors | Consistent structured error envelope | Medium | Planned |
| 23 | Performance | Repeatable SQLite and API benchmark suite | Medium | Implemented |
| 24 | Delivery | Reproducible source release packaging | Medium | Planned |
| 25 | Supply chain | Software inventory and dependency policy | Medium | Implemented |
| 26 | Operations | Backup lifecycle and restore procedure design | Medium | Planned |
| 27 | Operations | Startup, shutdown, maintenance, and incident runbooks | Medium | Planned |
| 28 | Governance | Independent production-readiness acceptance gates | High | Required before real data |
| 29 | API security | Strict JSON object parsing and malformed-input regression coverage | High | Implemented in strict-ingress branch |
| 30 | Frontend | Live lifecycle distributions, connection state, and visibility-aware refresh | Medium | Implemented in dispatch-history branch |
| 31 | Reporting | Exact dispatch lifecycle aggregates in the summary API | Medium | Implemented in dispatch-history branch |
| 32 | Frontend | Unit roster status filtering and visible-result count | Medium | Implemented in dispatch-history branch |
| 33 | Frontend | Accessible character counters for bounded forms | Medium | Implemented in dispatch-history branch |

## Implemented milestones

### Milestone A — Database operational maintenance

- Read-only integrity and foreign-key checks.
- Required schema, index, and audit-trigger checks.
- Verified SQLite online backup.
- Explicit overwrite protection.
- Maintenance unit tests and operating guide.

### Milestone B — Scalable incident register

- Opaque URL-safe cursor validation.
- Stable keyset pagination ordered by creation time and UUID.
- Status and severity filters.
- Severity index and schema version 3 migration.
- Browser previous/next navigation and filter controls.
- JavaScript syntax validation in CI.

### Milestone C — Audit history navigation

- Stable descending keyset pagination on the audit event integer key.
- Optional record-type and record-ID filters with validated values.
- Incident-specific history retrieval that first verifies the incident exists.
- Dashboard audit page navigation and record filters.
- Direct History action from each incident row.

### Milestone D — Request observability

- Fresh random request correlation ID for each parsed HTTP request.
- X-Request-ID response header on successful and error responses.
- Structured request log object containing method, path, status, duration, and request ID.
- Query strings, request bodies, record descriptions, and unit labels excluded from request logs.
- HTTP regression tests for identifier presence and uniqueness.

### Milestone E — API contract publication

- OpenAPI 3.1 contract in JSON format for the loopback API.
- Request and response schemas for all 14 supported API paths.
- Pagination, error response, and correlation-header documentation.
- Standard-library regression tests for path inventory, local schema references, page limits, and loopback-only server declaration.

### Milestone F — Dashboard accessibility guardrails

- Static HTML checks for document language and main landmark.
- Unique DOM identifier checks.
- Accessible labels for all form controls.
- Accessible names and explicit types for buttons.
- Navigation landmark names and table header scope checks.

### Milestone G — SQLite pagination performance baseline

- Opt-in synthetic incident benchmark with configurable fixture size, page size, and iterations.
- Median and p95 latency reporting.
- SQLite query-plan verification for the severity index.
- Automated query-plan regression check in the standard test suite.

### Milestone H — Runtime dependency and software inventory

- Inventory the Python and browser runtime dependencies.
- Document pinned GitHub Actions dependencies separately from application packages.
- Parse application Python ASTs and reject undeclared third-party imports.
- Reject external HTTP origins in the browser entry point.
- Document the dependency introduction review process.

### Milestone I — Strict JSON ingress

- Reject duplicate object member names at every nesting level.
- Reject non-standard NaN/Infinity tokens and floating-point overflow to infinity.
- Reject unpaired surrogate escapes and malformed UTF-8.
- Convert deeply nested parser failures into controlled validation errors rather than generic server errors.
- Keep the existing 64 KiB request-body limit and top-level JSON-object contract.
- Add isolated parser tests and HTTP-level regression cases; no runtime dependency is added.

### Milestone J — Coverage and static security quality gates

- Pin development-only `coverage` and `bandit` tools separately from the application runtime.
- Measure branch-aware coverage across the `opus` package and fail CI below 70%.
- Run Bandit against application and repository scripts with medium severity and confidence floors.
- Cache the pinned development tool installation in GitHub Actions.
- Document local commands, scope, exclusions, and the limits of these automated checks.

### Milestone K — Indexed dispatch history

- Upgrade the SQLite schema to version 4 with chronological and status-filtered dispatch indexes.
- Add stable cursor-based dispatch pagination with an allowlisted lifecycle-status filter.
- Preserve the legacy dispatch-list endpoint and all human-directed dispatch state transitions.
- Add an accessible dashboard status selector and previous/next page controls.
- Extend OpenAPI, database diagnostics, schema migration tests, API tests, and query-plan regression checks.

### Milestone L — Live dashboard summaries and refresh state

- Display real aggregate incident lifecycle and unit availability distributions from `GET /api/summary`.
- Expose syncing, connected, and unavailable states with a local last-updated timestamp.
- Refresh at a bounded 30-second cadence while the page is visible and refresh when returning to the tab.
- Coalesce overlapping refresh requests and queue a follow-up refresh after forced user or mutation refreshes.
- Add static dashboard contract tests for live progress bars, connection semantics, and visibility-aware polling.

### Milestone M — Dispatch lifecycle aggregate reporting

- Extend the existing summary API with a grouped SQLite dispatch-status count.
- Publish the additive response field and all five lifecycle statuses in OpenAPI.
- Display a third live dispatch-pipeline panel without calculating totals from the legacy 500-row list endpoint.
- Add store, HTTP, API-contract, and live dashboard regression coverage.

### Milestone N — Unit roster filtering

- Add an accessible unit status selector for all, available, assigned, and out-of-service states.
- Filter only the bounded unit records already loaded from the local API.
- Show the visible-result count and a status-specific empty state.
- Keep assignment selectors on the unfiltered unit data and preserve server-side availability validation.

### Milestone O — Bounded-form interaction feedback

- Display live character counts for bounded incident, unit, location, description, and dispatch-note fields.
- Associate each counter with its control without forcing a screen-reader announcement on every keystroke.
- Emphasize near-limit input and restore the count after a form reset.
- Keep browser maximum lengths and server-side validation authoritative.

## Recommended sequence

1. Complete review of the existing analytics and CSV pull request independently.
2. Add coverage reporting and static security scanning appropriate to the zero-third-party-dependency stack.
3. Add request IDs and structured logs without storing sensitive payloads.
4. Publish and validate an OpenAPI contract.
5. Add accessibility and performance regression checks.
6. Add security scanning and coverage reporting with pinned, maintained tooling.
7. Conduct a second architecture and security review.
8. Keep live-data deployment blocked until identity, authorization, encryption, independent audit, retention, recovery, legal/privacy, and acceptance requirements are met.

## Explicitly excluded

The roadmap does not include automated dispatch selection, predictive policing, suspect scoring, facial recognition, biometric identification, person-level surveillance, or enforcement recommendations. These capabilities are outside the demonstrator's stated purpose and safety boundary.
