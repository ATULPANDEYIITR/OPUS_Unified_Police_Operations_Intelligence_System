# Changelog

All notable changes to OPUS are documented here.

## [0.2.0] - 2026-12-27

### Added
- Date-bounded aggregate analytics for incident severity/status, dispatch status/completion, unit utilisation, and daily incident trend.
- Dashboard period selection for 7, 30, and 90 days.
- CSV downloads for up to 500 recent incidents, dispatches, and audit events.
- Spreadsheet formula-cell neutralization on CSV exports.
- Store and HTTP regression coverage for analytics periods, aggregate buckets, export headers, and formula injection.

### Improved
- Keep reporting aggregate-only; no person scoring, prediction, surveillance, automated allocation, or enforcement recommendations are introduced.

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
- Synthetic incident intake, controlled status transitions, unit roster, and manual dispatch lifecycle.
- SQLite persistence, parameterized statements, transactional updates, and append-only application audit events.
- Loopback-only JSON API and responsive browser dashboard without third-party runtime dependencies.
- Unit, HTTP integration, and concurrency tests.
- GitHub Actions CI for Python 3.11, 3.12, and 3.13.
- Setup, security, architecture, configuration, and troubleshooting documentation.

### Safety
- Clearly mark the application as a synthetic-data demonstrator, not a live police platform.
