# Production evidence storage, notifications and backups

## Evidence storage architecture

GovConnectX supports PostgreSQL through SQLAlchemy and the Psycopg 3 driver, plus an S3-compatible private object storage backend for report evidence.

Managed PostgreSQL connection strings supplied as `postgres://` or `postgresql://` are normalized to SQLAlchemy's `postgresql+psycopg://` dialect. The backend installs `psycopg[binary]`; use the provider-issued connection string, keep credentials in backend secrets, and require TLS/SSL according to the managed provider's connection instructions.

- Local development can continue using the private local filesystem.
- When S3 credentials and bucket configuration are present, new evidence is written to the S3-compatible bucket.
- The database records the storage backend for each attachment so old local attachments remain distinguishable from new object-storage attachments.
- S3 objects use generated opaque keys under `report-evidence/`; client filenames are metadata only.
- No public object URL is returned. Downloads are streamed through the authenticated API after existing report ownership/jurisdiction checks.
- SHA-256 is recorded as object metadata and in the attachment record.
- Provider-side bucket encryption should be enabled. An optional server-side-encryption header can be configured where supported.

## Production upload gate

When `ENVIRONMENT=production` or the deployment is detected as Render, uploads are rejected unless:
1. A bucket, access key and secret key are configured.
2. A ClamAV host is configured.
3. The scanner is reachable and returns a clean `INSTREAM` result for each file.

A missing/unavailable scanner fails closed. Infected or unscannable files are not stored. Local development may run without ClamAV, but production must not.

### Required object-storage and scanner settings

- `OBJECT_STORAGE_BUCKET`
- `OBJECT_STORAGE_ACCESS_KEY_ID`
- `OBJECT_STORAGE_SECRET_ACCESS_KEY`
- `OBJECT_STORAGE_REGION` (use `auto` for providers such as R2 when required)
- `OBJECT_STORAGE_ENDPOINT_URL` (blank for AWS S3)
- `CLAMAV_HOST`
- Optional: `CLAMAV_PORT`, `CLAMAV_TIMEOUT_SECONDS`, `OBJECT_STORAGE_SERVER_SIDE_ENCRYPTION`

Configure the bucket as private. Do not grant public read/list permissions. Restrict credentials to required bucket and object operations. Store secrets only in the backend service's secret environment, never in Git or frontend variables.

### Migration notes

Existing local evidence records retain `storage_backend=local`. New uploads use `storage_backend=s3` when S3 configuration is complete. Before moving an existing deployment to a new bucket, copy its existing evidence files and update a verified migration mapping; do not simply change the environment variable and strand old files.

## Email and SMS notification delivery

Report auto-routing, assignment, status changes and escalations create durable notification outbox rows for enabled channels.

- Email is queued when email notifications are enabled (or no preference record exists).
- SMS is queued only for an active account with a verified phone number, explicit SMS consent and no recorded consent revocation.
- SMS content is intentionally brief and does not include report titles or user-submitted content.
- The API queues durable delivery rows; a separate worker processes due deliveries, reclaims stale `sending` rows, and runs retention cleanup.
- Retry attempts are bounded; transient and permanent failures are classified and retained for administrator review.
- Termii message references and provider delivery receipts are persisted. The Termii delivery-report webhook verifies the configured HMAC-SHA512 signature before updating delivery state.
- Administrators can review dead-letter deliveries and replay eligible failures through an audited action.
- Account activity, current destination, verified phone number and current SMS consent are rechecked before dispatch and manual replay.
- Admin monitoring masks destination addresses/numbers and does not expose message bodies.

Configure SMTP (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` and TLS settings) and Termii (`TERMII_API_KEY`, `TERMII_SENDER_ID`, optional `TERMII_API_URL` and `SMS_TIMEOUT_SECONDS`) in both the API and worker environments. Use verified sender identities and provider delivery monitoring.

Deploy the worker as a separate background process using `python -m app.workers.notification_worker`, the same `DATABASE_URL`, and the same delivery-provider secrets as the API. See [NOTIFICATION_OUTBOX.md](NOTIFICATION_OUTBOX.md) and [SMS_NOTIFICATIONS.md](SMS_NOTIFICATIONS.md).

**Delivery is at-least-once, not exactly-once.** A process crash after a provider accepts a message but before GovConnectX records success can cause a duplicate. A provider receipt is evidence reported by that provider, not proof that a person read the message. Production SMTP/Termii credentials, sender verification, webhook registration, worker supervision and live provider delivery tests still require deployment configuration. Do not rely on email/SMS for emergency dispatch.

## Backup and recovery requirements

The code cannot create or prove a reliable production backup policy by itself. Configure and verify these operational controls before launch:

1. **Managed PostgreSQL:** enable the appropriate managed backup/PITR plan for the production project; record retention and recovery-point/recovery-time objectives.
2. **Object storage:** enable bucket versioning or an equivalent recovery control, encryption at rest, lifecycle/retention rules, and a separate backup copy for evidence that must be retained.
3. **Database/object consistency:** attachment rows and objects must be restored to compatible points in time. Retain object versions long enough to cover the database recovery window.
4. **Restore drills:** regularly restore the database to a staging project and verify representative attachment downloads through the authenticated API.
5. **Access control:** separate production runtime credentials from backup credentials; use least privilege and rotate credentials.
6. **Monitoring:** alert on failed uploads, failed malware scans, notification delivery failures, database connection errors and backup job failures.
7. **Incident response:** document who can disable uploads, rotate credentials, restore the database and recover object versions.

Do not claim that backups are active until provider settings and a restore test have been verified.

## Remaining production security work

- Configure production SMTP/Termii credentials, sender identities and the signed Termii delivery-report webhook; supervise the separate worker.
- Add periodic malware rescanning, quarantine/review and orphaned-object cleanup.
- Complete formal data retention/deletion workflows and a privacy impact assessment.
- Review authentication token storage and hardened refresh/session handling.
- Run dependency, API authorization, penetration, load and accessibility testing before public launch.


## Versioned database migration foundation

Alembic is the production schema-change mechanism under `backend/alembic.ini`.
Application startup applies `alembic upgrade head` before geographic seeding
or serving requests. Fresh databases are bootstrapped by the Alembic baseline;
existing complete schemas are validated and adopted. Revision
`20261204_0010` versions the legacy extensions that were previously applied
through ad-hoc startup SQL.

### Fresh and existing databases

1. Back up the database before any schema operation.
2. Set `DATABASE_URL` to the intended database. Production must use the
   provider-issued managed PostgreSQL connection string stored as a backend
   secret.
3. Start the API. Alembic creates absent tables, validates existing tables,
   and applies the ordered revisions before the API seeds geographic data.
4. Confirm the deployed revision with `python -m alembic current` from the
   `backend` directory.

The baseline is additive: it creates absent tables but does not replace
existing tables or remove rows. If an existing table is incomplete, migration
startup fails with a diagnostic rather than stamping an incomplete schema.
Do not use `alembic stamp head` to bypass validation.

Useful commands:

```powershell
cd backend
python -m alembic current
python -m alembic history
python -m alembic upgrade head
```

Revision `20261204_0010` intentionally blocks downgrade because the migrated
columns may contain live report, user and geography data. Recover from a
verified backup or create a data-preserving forward migration; do not assume
a code rollback reverses a database migration.

The CI pipeline now runs the complete migration chain against an ephemeral
PostgreSQL service and exercises a real custom-format backup/restore roundtrip.
This is repeatable compatibility evidence, not a production restore drill.
Managed database provisioning, scheduled backups, object-store recovery and
a staging restore exercise remain separate operational tasks.


## Production deployment preflight

After setting production secrets and applying the Alembic migrations, run this
preflight from the `backend` directory before routing public traffic:

```powershell
$env:ENVIRONMENT = "production"
python -m scripts.production_preflight
```

The command checks explicit HTTPS CORS origins and trusted API hosts, a live
PostgreSQL connection, exact agreement between the database's Alembic revision
and the repository migration head, a clean ClamAV scan, and a disposable
private-object-storage write/read/delete round trip. It prints only pass/fail
labels and exception types; it deliberately withholds exception details that
could contain deployment secrets. It exits non-zero if any check fails.

The object-storage probe creates a uniquely named object under
`report-evidence/`, verifies the returned bytes, deletes it, and confirms it
is no longer readable. Use a dedicated production preflight credential with
permission to perform these operations. The probe is not a substitute for
reviewing bucket policy, encryption, retention, versioning, backups, privacy
requirements or a full restore drill. Do not run it against a bucket where
creating and deleting a small temporary object is prohibited.
