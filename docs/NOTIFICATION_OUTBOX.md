# Durable notification outbox

## How delivery works

Report auto-routing, assignment, status changes and escalations create durable delivery rows for each channel the recipient has enabled.

- Email delivery is queued only when email notifications are enabled (or no preference record exists).
- SMS delivery is queued only when the account is active, the number is verified, SMS is enabled, and consent has not been revoked.
- SMS text contains a short event notice and directs the user to sign in; report titles and user-submitted content are not copied into SMS.
- The API may attempt the first delivery after the request transaction completes; the separate worker handles scheduled retries, abandoned claims and retention cleanup.
- Retry schedules are bounded. Transient and permanent provider failures are classified; exhausted deliveries are retained for administrator review.
- Termii message references and provider delivery receipts are persisted. The signed delivery-report webhook verifies HMAC-SHA512 before reconciling provider status.
- Administrators can inspect masked delivery metadata and use the audited dead-letter replay action for eligible failures.
- Account activity, current destination, verified phone number and current SMS consent are rechecked before each worker dispatch and manual replay.

## Run locally

Start the API as usual, then start the worker from a second terminal:

```powershell
cd C:\Users\gentle\govconnectx\backend
.\.venv\Scripts\python.exe -m app.workers.notification_worker
```

The worker uses the same `DATABASE_URL`, SMTP and Termii environment variables as the API. Optional tuning:

- `NOTIFICATION_WORKER_POLL_SECONDS=15` (clamped to 5–3600 seconds)
- `NOTIFICATION_WORKER_BATCH_SIZE=25` (clamped to 1–100)

The worker waits for the Alembic-created delivery tables before processing. It handles SIGTERM/SIGINT by finishing the current delivery cycle and exiting during the next idle wait. If the worker is stopped while a delivery is in progress, the existing stale-claim recovery makes the row eligible for a later worker attempt.

## Supervised Linux deployment (systemd example)

The repository includes an example unit at
`deploy/systemd/govconnectx-notification-worker.service`. It is a reference
for Linux hosts using systemd; it does not assume that GovConnectX is currently
deployed on a particular provider.

1. Install the backend release and virtual environment under
   `/opt/govconnectx/backend`, and create a dedicated `govconnectx` service
   user/group with read access to the release.
2. Create `/etc/govconnectx/notification-worker.env` containing only the
   worker's required database, SMTP, Termii and tuning settings. Keep it
   root-owned with mode `0600`; do not commit it.
3. Review the unit's `WorkingDirectory`, `ExecStart`, `User` and `Group`
   values for the host layout, then install it:
   
   ```sh
   sudo install -m 0644 deploy/systemd/govconnectx-notification-worker.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now govconnectx-notification-worker
   sudo systemctl status govconnectx-notification-worker
   ```

4. Inspect logs with
   `sudo journalctl -u govconnectx-notification-worker -f`. Configure the
   host's normal service monitoring to alert if the unit is inactive or
   repeatedly restarting.
5. Start with one worker instance. The row-claiming transaction uses database
   row locks on PostgreSQL; test concurrency and provider rate limits before
   increasing worker count.

The worker is a separate process from the API. Do not run multiple copies
inside every API web process. On a non-systemd platform, use its supervised
background-worker process type with the same command:
`python -m app.workers.notification_worker`.

## Monitoring

System Administrators can view `GET /api/v1/admin/notification-deliveries`
from the Command Centre. The endpoint shows counts by channel/status and
recent attempts with masked destinations; it does not expose message bodies
or full recipient addresses.

Supported filters: `status=queued|sending|sent|failed`,
`channel=email|sms`, and `limit=1..100`.

Monitor both the process state/logs and delivery backlog. A running process
does not prove that SMTP/Termii credentials are valid or that a provider has
delivered a message. Configure provider-side delivery monitoring and alert on
growing failed/dead-letter counts.

## Delivery semantics and limitations

- This is an at-least-once delivery design. A process crash after a provider accepts a message but before the database records success can cause a duplicate.
- A provider receipt is evidence reported by that provider, not proof that a person read the message.
- Production SMTP/Termii credentials, verified sender identities, webhook registration and a live provider-delivery exercise still require deployment configuration.
- Retention cleanup runs in the worker; define and verify the production retention policy before long-running use.
- Do not rely on SMS or email for emergency dispatch.
