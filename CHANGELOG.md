# Changelog

All notable changes to OPUS are documented here.

## [Unreleased]

### Added

- Accessible character counters with near-limit feedback and reset-aware updates for all bounded text-entry fields.
- Unit roster status filtering with live visible-result counts.
- Aggregate dispatch lifecycle counts in the summary API and a third live dispatch-pipeline distribution panel.
- Live dashboard lifecycle distributions, explicit connection/last-sync state, and visibility-aware 30-second data refresh.
- Vibrant responsive dashboard styling and an accessible light/dark theme switch with local preference persistence.
- Indexed cursor-paginated dispatch history with lifecycle-status filtering, responsive dashboard navigation, and schema-v4 query indexes.
- Pinned development-only coverage and Bandit tooling, a 70% branch-aware application coverage gate, and medium-severity static security analysis in CI.
- Strict JSON ingress for API request objects, including duplicate-key rejection, finite-number enforcement, Unicode scalar validation, and safe handling of excessive nesting.
- Verified SQLite backup recovery to a separate destination, with read-only source validation, destination integrity/schema checks, row-count comparison, atomic publication, explicit overwrite protection, and SHA-256 artifact digests.
- Read-only SQLite integrity diagnostics and verified online backup utility.
- Stable cursor-based incident pagination with status and severity filters.
- Responsive incident register page controls and JavaScript syntax validation in CI.
- SQLite schema version 3 severity index and migration regression coverage.
- Cursor-paginated audit history, record-type/record-ID filters, and incident-specific audit timelines.
- Dashboard audit filters, page controls, and direct incident History actions.
- Per-request random correlation IDs in response headers and structured privacy-conscious HTTP log events.
- OpenAPI 3.1 contract for all supported routes, request schemas, response headers, and pagination.
- Dashboard accessibility contract tests and SQLite severity-index query-plan regression coverage.
- Opt-in synthetic data benchmark for paginated incident retrieval with median/p95 latency output.
- Runtime dependency inventory and automated enforcement of standard-library-only application imports.

## [0.1.2] - 2026-12-23

### Fixed

- Enforce the one-active-dispatch-per-unit rule with a SQLite partial unique index, independent of application checks.
- Translate active-assignment uniqueness violations into a safe workflow conflict.
- Verify that concurrent dispatch assignment and incident resolution cannot both succeed.

### Improved

- Add an additive schema migration from database version 1 to version 2.
- Add regression tests for database constraints, migration, and concurrent lifecycle transitions.

## [0.1.1] - 2026-12-23

### Fixed
- Prevent incident resolution while related dispatches are active.
- Align the dashboard's next action with active dispatch state.
- Reject Unicode control characters in normal text fields while allowing multiline descriptions.
- Return sanitized JSON for unsupported HTTP methods and malformed request handling.

### Improved
- Prevent duplicate form submissions while create and dispatch operations are in progress.
- Add regression coverage for multi-unit dispatch consistency, strict resource routing, and safe HTTP method handling.
- Preserve clear success feedback when a saved change is followed by a failed dashboard refresh.

## [0.1.0] - 2026-12-23

### Added
- Synthetic incident intake, controlled status transitions, and operational unit roster.
- Human-directed dispatch lifecycle with atomic assignment, cancellation, and unit release.
- SQLite persistence, parameterized statements, transactional updates, and append-only application audit events.
- Loopback-only JSON API and responsive browser dashboard without third-party runtime dependencies.
- Unit, HTTP integration, and concurrency tests.
- GitHub Actions CI for Python 3.11, 3.12, and 3.13.
- Setup, security, architecture, configuration, and troubleshooting documentation.

### Changed
- Replaced the initialization-only entry point with a usable local application.
- Removed the unused C++ hello-world and CMake scaffold in favour of one supported Python runtime.

### Safety
- Clearly marked the application as a synthetic-data demonstrator, not a live police platform.
