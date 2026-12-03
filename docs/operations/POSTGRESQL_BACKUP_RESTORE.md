# PostgreSQL backup and restore runbook

This runbook provides repeatable operator commands; it does NOT mean a backup schedule or managed database has been configured. Do not mark production recovery complete until the deployment owner has configured the provider, stored credentials securely, and completed a timed restore drill.

## Prerequisites

- A managed PostgreSQL instance and a dedicated backup identity with only the permissions required to read the application database.
- PostgreSQL client tools (pg_dump, pg_restore) compatible with the server major version.
- A secure execution environment with outbound database access.
- Provider-side encryption at rest and a separate, access-controlled backup destination. Do not keep the only backup on the application host.
- A secret manager for DATABASE_URL; never put credentials in shell history, source control, CI logs, or command-line arguments. The scripts remove the URL password from child-process arguments and pass it through a short-lived mode-0600 PGPASSFILE.

## Create and verify a backup

Run from the repository root (or set BACKUP_DIR to a protected mount):

    export DATABASE_URL   # inject from your secret manager
    export BACKUP_DIR=/secure/govconnectx-backups
    bash backend/scripts/backup_postgres.sh

The script creates a custom-format dump with restrictive file permissions, validates its archive directory with pg_restore --list, and only then renames it to the final .dump filename. A successful local dump is not proof of recoverability. Copy the verified file to a separate encrypted destination and retain provider-native automated backups/PITR as an independent recovery layer.

## Restore to a disposable target first

**Restore is destructive to objects with matching names in the target database.** Always restore to a new, isolated database first; do not point this command at production for a routine test.

    export DATABASE_URL   # inject the disposable restore target URL
    export BACKUP_FILE=/secure/govconnectx-backups/govconnectx-YYYYMMDDTHHMMSSZ.dump
    export ALLOW_DESTRUCTIVE_RESTORE=YES
    bash backend/scripts/restore_postgres.sh

The script validates the archive, removes the URL password from child-process arguments, uses a short-lived mode-0600 PGPASSFILE, requires the exact phrase RESTORE-GOVCONNECTX, and performs the restore in one transaction. It refuses to run without the explicit destructive-restore opt-in.

After restore:

1. Run 'cd backend && alembic current' and 'alembic heads'; confirm the database revision is expected.
2. Start the API against the restored database and run the backend smoke/acceptance suite.
3. Verify representative citizens, reports, comments, notification records, and audit history.
4. Verify evidence objects are present and readable. Database dumps do not include S3-compatible evidence objects; restore media from the separately protected object-storage backup/versioning process and verify record-to-object consistency.
5. Record duration, errors, row/sample verification, operator, and the resulting RPO/RTO evidence. Do not return traffic until checks pass.

## Scheduling and retention

Configure scheduling in the selected managed database provider or a dedicated backup runner, not in the web API process. Use least-privilege credentials, encrypted off-site copies, retention/lifecycle policies, failure alerts, and periodic restore drills. Set RPO/RTO targets with the service owner; this repository intentionally does not invent those targets. Keep backup access separate from normal application credentials.

## Migration deployment sequence

GovConnectX has an Alembic environment and versioned revisions under backend/migrations/versions. For a controlled deployment:

1. Take and verify a pre-deployment backup.
2. Check 'alembic current' and 'alembic heads' from backend/.
3. Review pending revision scripts and compatibility with the deployed PostgreSQL version.
4. Run 'alembic upgrade head' as a one-off deployment step using the release's DATABASE_URL.
5. Verify the resulting revision with 'alembic current', then deploy/roll the API.
6. If migration fails, stop rollout and follow the restore/recovery plan; do not blindly downgrade data migrations.

Non-test application startup now applies the Alembic head before serving requests. The initial baseline revision creates missing tables for a fresh database and validates existing tables before adopting them; later revisions version incremental schema changes, including the legacy schema extensions. The old create_all()/legacy compatibility bootstrap remains limited to isolated test environments. Alembic is the production schema authority; review each revision and take a verified backup before deployment.
