# Local operations and database maintenance

OPUS is a local-only synthetic-data demonstrator. These maintenance commands do
not add network endpoints and do not change the application's operating
boundary.

## Database integrity check

Run from the repository root after the application has initialized its
database:

    python -m opus.maintenance --db data/opus.sqlite3 check

The command opens the SQLite database in read-only mode and reports:

- SQLite integrity-check results.
- Foreign-key violations.
- Current and supported schema versions.
- Required tables and row counts.
- Required performance indexes.
- The partial unique index that prevents multiple active dispatches per unit.
- The database triggers that prevent application-level audit updates/deletes.

The command exits with status 0 only when all checks pass. A non-zero exit
status means the database should not be treated as verified.

## Create a verified backup

    python -m opus.maintenance --db data/opus.sqlite3 backup ./backups/opus-2026-12-28.sqlite3

The backup uses SQLite's online backup API. It writes a temporary file in the
destination directory, checks the resulting database, compares table row
counts with the source, and publishes the verified backup only after those
checks pass. Existing destinations are not overwritten unless --overwrite
is explicitly supplied.

    python -m opus.maintenance --db data/opus.sqlite3 backup ./backups/opus-latest.sqlite3 --overwrite

The utility requests restrictive file permissions where the operating system
supports them. It does not encrypt backups, upload them, rotate them, or restore
them automatically. Keep backups outside the Git working tree and protect them
using operating-system access controls.

## Recovery exercise

1. Stop the local OPUS server before copying or moving database files manually.
2. Run the integrity check against the candidate backup.
3. Keep the original database untouched.
4. To perform a recovery exercise, copy the verified backup to a separate
   test path and point a local OPUS instance at that copy with --db.
5. Confirm the synthetic records and workflows behave as expected before
   treating the exercise as complete.

The project does not currently provide an in-place restore command. Manual
recovery should be performed only against a separate test copy.

## Safety and production limitations

- Use synthetic, non-identifying records only.
- The database and backups are plaintext.
- A successful integrity check is not proof that a database is authentic,
  complete, or tamper-proof.
- SQLite audit triggers protect against ordinary application updates and
  deletes, not an operator who can directly alter the database file.
- Do not place database backups in source control.
- Do not expose the HTTP server or maintenance functions to a network.
- Real operational use requires independent security and privacy review,
  authenticated access, least-privilege authorization, encryption and key
  management, protected backup storage, external tamper-evident audit,
  retention controls, disaster-recovery testing, and formal agency approval.
