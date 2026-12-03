# GovConnectX database migrations

GovConnectX uses Alembic as the schema-change history for SQLite development
and managed PostgreSQL deployments. Application startup applies
`alembic upgrade head` before seeding the geographic directory or serving
requests. Production startup no longer runs ad-hoc schema alterations.

## Fresh database

1. Set `DATABASE_URL` to the target database. For production, use the managed
   PostgreSQL provider's private connection string and keep it in the deployment
   secret store.
2. Set `ENVIRONMENT=production`.
3. Start the API. The Alembic baseline creates missing application tables,
   validates the registered schema, and applies every subsequent revision.
4. Confirm the deployed revision with `alembic current` from the
   `backend` directory. The current revision is recorded in
   `alembic_version`.

The baseline is additive: it creates absent tables but does not replace
existing tables or remove rows. If an existing table is incomplete, startup
fails with a schema diagnostic rather than stamping an incomplete database.

## Existing database adoption

Back up the database before changing versions. Existing installations that
already have the complete schema are validated and adopted by the baseline.
The incremental revisions then apply any missing schema changes. Do not use
`alembic stamp head` to bypass validation.

Useful commands from `backend`:

```powershell
python -m alembic current
python -m alembic history
python -m alembic upgrade head
```

For a one-off maintenance window, run the upgrade command explicitly before
deploying the application. Startup also checks and applies pending revisions,
so all running instances must use the same release and should be deployed with
a single migration leader or deployment-level serialization.

## Rollback and recovery

Take and verify a database backup before applying migrations. Revision
`20261204_0010` consolidates previously unversioned schema extensions; its
downgrade is intentionally blocked because those columns may already contain
live user and report data. Recover from a verified backup or create a
data-preserving forward migration. Do not assume a code rollback reverses a
database migration.

Alembic migration success does not prove that a managed database is provisioned,
that backups are configured, or that a restore drill has succeeded. Those
remain separate deployment and operational acceptance tasks.
