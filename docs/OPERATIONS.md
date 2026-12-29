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

    python -m opus.maintenance --db data/opus.sqlite3 backup ./backups/opus-2026-12-29.sqlite3

The backup uses SQLite's online backup API. It writes a temporary file in the
destination directory, checks the resulting database, compares table row
counts with the source, and publishes the verified backup only after those
checks pass. Existing destinations are not overwritten unless --overwrite
is explicitly supplied.

    python -m opus.maintenance --db data/opus.sqlite3 backup ./backups/opus-latest.sqlite3 --overwrite

The utility requests restrictive file permissions where the operating system
supports them. It does not encrypt backups, upload them, or rotate them. Keep
backups outside the Git working tree and protect them using operating-system
access controls.

## Restore a verified backup

Restore a backup to a separate database path:

    python -m opus.maintenance --db ./backups/opus-2026-12-29.sqlite3 restore ./recovery/opus-restored.sqlite3

The restore operation:

1. Opens the source backup in read-only mode.
2. Checks SQLite integrity, foreign keys, schema version, required tables,
   indexes, and audit triggers.
3. Copies the source with SQLite's online backup API to a temporary file in
   the destination directory.
4. Verifies the copied database and compares its table row counts with the
   source backup.
5. Publishes the verified copy only after every check passes.

The source backup is never modified. The result includes a SHA-256 digest of
the published database file so operators can compare the artifact with a
separately recorded digest. This checksum detects accidental byte changes; it
does not prove who created the backup or protect against an attacker who can
replace both the file and its recorded digest. The destination is not
overwritten unless the explicit --overwrite flag is supplied:

    python -m opus.maintenance --db ./backups/opus-2026-12-29.sqlite3 restore ./recovery/opus-restored.sqlite3 --overwrite

The destination must differ from the source and must not be a symbolic link.
The utility requests restrictive file permissions where the operating system
supports them. It does not restore in place, stop a running application, or
replace the configured default database automatically.

## Recovery exercise

1. Stop the local OPUS server.
2. Select a candidate backup and run the read-only integrity check against it.
3. Restore it to a new, separate path such as `./recovery/opus-restored.sqlite3`.
4. Start a local OPUS instance against that restored copy:

       python -m opus --db ./recovery/opus-restored.sqlite3 --port 8081

5. Confirm the synthetic records and workflows behave as expected.
6. Keep the original database and source backup unchanged until the recovery
   exercise has been reviewed.

Do not point a live application at a destination while another process is
writing to it. The restore command is a file-level recovery utility, not a
zero-downtime database replacement mechanism.

## Safety and production limitations

- Use synthetic, non-identifying records only.
- The database, backups, and restored copies are plaintext.
- A successful integrity check is not proof that a database is authentic,
  complete, or tamper-proof.
- SQLite audit triggers protect against ordinary application updates and
  deletes, not an operator who can directly alter the database file.
- Do not place database backups or restored databases in source control.
- Do not expose the HTTP server or maintenance functions to a network.
- Real operational use requires independent security and privacy review,
  authenticated access, least-privilege authorization, encryption and key
  management, protected backup storage, external tamper-evident audit,
  retention controls, disaster-recovery testing, and formal agency approval.
