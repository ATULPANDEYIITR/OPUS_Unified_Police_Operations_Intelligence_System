# Software inventory and dependency policy

**Scope:** OPUS application runtime and repository-owned browser assets  
**Reviewed:** 2026-12-28

## Runtime dependency inventory

| Component | Runtime dependency | Policy |
| --- | --- | --- |
| Backend | Python 3.11 or newer standard library | No third-party Python packages |
| Persistence | Python sqlite3 module and SQLite library bundled with the Python runtime | No external database service |
| HTTP server | Python standard-library http.server implementation | Local loopback only |
| Frontend | Browser-native HTML, CSS, and JavaScript | No external scripts, fonts, package manager, or CDN |
| API description | Static OpenAPI 3.1 JSON document | Documentation only; no runtime parser |
| Tests | Python unittest, ast, html.parser, and other standard-library modules | No test framework dependency |

The runtime package imports only Python standard-library modules and local OPUS
modules. The browser dashboard loads its application script and stylesheet
from the same local origin.

## Build and CI dependencies

The GitHub Actions workflow uses the following externally maintained actions:

- actions/checkout, pinned to a full commit SHA in the CI workflow.
- actions/setup-python, pinned to a full commit SHA in the CI workflow.
- GitHub-hosted Ubuntu runner image and its system-provided Python/Node runtimes.

GitHub Actions dependencies are separate from application runtime dependencies.
The runner image and tools it supplies are managed by the GitHub-hosted runner
environment and can change over time.

## Runtime dependency policy

Before introducing a third-party runtime or development dependency:

1. Document the capability that cannot reasonably be provided by the standard
   library or existing local code.
2. Review project maintenance, license, security posture, update cadence, and
   transitive dependency footprint.
3. Pin the version in a reproducible manifest or workflow installation step.
4. Add a compatible security-update process and CI validation.
5. Record the new dependency and purpose in this inventory and README.

Do not add a package solely for convenience when a small, well-tested standard
library implementation is sufficient.

## Automated checks

The unittest suite parses the Python application package and rejects imports
outside the standard library or local OPUS modules. It also verifies that the
browser entry point does not load external HTTP origins. Coverage.py runs the
full suite with branch measurement and enforces a 70% combined application
coverage threshold. Bandit scans the application and repository scripts for
medium-or-higher severity findings at medium-or-higher confidence. These checks
protect the current zero-third-party-runtime policy; they are not a complete
software composition analysis, dependency vulnerability scanner, or
penetration test.

## Known limitations

- The GitHub-hosted runner image is not locked to an immutable virtual machine.
- The Python distribution supplies the SQLite library; its exact patch level
  depends on the selected Python runtime build.
- No SBOM or lockfile is required while the project has no third-party runtime
  dependencies. If one is introduced, generate and verify an SBOM in CI.
- This inventory does not attest to GitHub Actions or runner image integrity.

## SQLite schema update

The current development branch advances the SQLite schema to version 4.
The upgrade adds two read indexes to the existing `dispatches` table:

- `idx_dispatches_created` supports default chronological keyset pages.
- `idx_dispatches_status_created` supports lifecycle-status-filtered pages.

No tables, columns, or external database services are added. Initialization
uses `CREATE INDEX IF NOT EXISTS`, so an existing version-3 database acquires
the new indexes and advances its schema version without rewriting dispatch
records. Read-only maintenance diagnostics include both indexes in the required
schema inventory.
