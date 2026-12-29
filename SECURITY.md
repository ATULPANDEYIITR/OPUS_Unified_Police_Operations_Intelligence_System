# Security policy and deployment boundary

## Intended use
OPUS is a local development demonstrator. Use synthetic, non-identifying records only. Do not enter personal information, protected case information, evidence, intelligence holdings, credentials, or live operational details.

## Current safeguards
- HTTP binds only to loopback addresses.
- The API rejects oversized and non-JSON request bodies; strict decoding also rejects duplicate object keys, non-standard/non-finite numbers, invalid Unicode scalar values, and pathological nesting.
- Inputs are bounded and validated against explicit workflow states.
- SQLite statements are parameterized and dispatch assignment is transactional.
- Application audit events are append-only through database triggers.
- The local maintenance CLI can run read-only SQLite integrity/schema checks, create verified online backups, and restore backups to a separate verified destination.
- Backup and recovery results include SHA-256 artifact digests for byte-integrity comparison; these are not signatures or authenticity guarantees.
- HTTP responses include correlation IDs; structured request logs intentionally omit query strings and request bodies.
- Dashboard values are rendered as text, with a restrictive content security policy.
- No external JavaScript, CSS, fonts, or runtime packages are loaded.

## Important limitations
This demonstrator has no authentication, authorization, multi-tenant isolation, TLS, encryption at rest, encrypted backups, external tamper-evident audit service, retention workflow, or tested incident response process. SQLite triggers do not protect against a privileged database-file operator. The local database and maintenance backups are plaintext. A passing integrity check or matching SHA-256 digest does not establish authenticity or tamper resistance. Backup files must remain outside source control and be protected with operating-system access controls. The API is not safe to expose to a LAN, the public internet, or a reverse proxy.

## Before real deployment
Require an agency-approved identity provider, least-privilege access control, network segmentation, TLS, encryption and key management, protected backups, external immutable audit storage, data retention, privacy/legal review, accessibility validation, penetration testing, load testing, disaster recovery, operator training, and formal agency acceptance.

Do not use this project for live police operations or real personal/case data.
