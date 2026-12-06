# Notification delivery operations

GovConnectX persists opted-in email and SMS deliveries in the notification outbox. The separate worker processes queued deliveries and retries transient failures. This document describes the runtime contract; provider credentials and a supervised worker must still be configured in the deployment environment.

## Environment configuration

### SMTP email

- SMTP_HOST — SMTP relay hostname.
- SMTP_PORT — relay port (default 587).
- SMTP_FROM — verified sender address; falls back to SMTP_USER.
- SMTP_USER and SMTP_PASSWORD — relay credentials, stored only in the deployment secret manager.
- SMTP_USE_TLS — STARTTLS on port 587 by default.
- SMTP_USE_SSL — use implicit TLS when required by the provider; do not enable both SSL and STARTTLS.
- SMTP_TIMEOUT_SECONDS — connection timeout (default 10).

For SMTP, a successful send means the relay accepted the message. It does not prove delivery to the recipient's mailbox; ordinary SMTP does not provide a portable delivery receipt. Provider-specific email webhooks require a separate adapter before they can be treated as delivered.

### Termii SMS

- TERMII_API_KEY — Termii API key.
- TERMII_SENDER_ID — approved sender ID.
- TERMII_API_URL — optional regional send endpoint; defaults to the existing Nigeria endpoint.
- TERMII_SECRET_KEY — Termii webhook signing secret. This is separate from the API key.
- SMS_TIMEOUT_SECONDS — HTTP timeout (default 10).

Configure the Termii developer-console outbound delivery-report webhook to:

    https://YOUR_API_HOST/api/v1/webhooks/termii/delivery

GovConnectX verifies the X-Termii-Signature header as an HMAC-SHA512 digest of the exact raw request body using TERMII_SECRET_KEY. Requests without a configured secret or with an invalid signature are rejected. The handler correlates message_id with the stored Termii reference, records the provider status and receipt time, and treats Delivered as the terminal delivered state. A later failure event cannot downgrade a confirmed delivery.

Termii documents the outbound report fields (including message_id, receiver and status) and the X-Termii-Signature HMAC-SHA512 verification requirement in its official [Events and Reports documentation](https://developer.termii.com/events-and-reports).

## Worker process

Run one or more supervised worker instances from the backend directory:

    python -m app.workers.notification_worker

The worker waits for the notification schema, polls due outbox rows, retries transient failures with bounded exponential backoff, and runs the existing retention cleanup. Configure:

- NOTIFICATION_WORKER_POLL_SECONDS (minimum 5; default 15).
- NOTIFICATION_WORKER_BATCH_SIZE (1–100; default 25).
- NOTIFICATION_WORKER_ID — optional stable operator-assigned identifier; otherwise the worker uses hostname and process ID.
- LOG_LEVEL (default INFO).

Run the worker as a separate process/service from the FastAPI web process. Configure process supervision, restart policy, log collection and health alerts in the deployment platform. Do not run an unbounded worker loop inside an API request or web-server startup hook.


## Worker liveness and administrator monitoring

The worker writes a database heartbeat at startup, after each delivery in a batch, and after each completed cycle. A systemd unit example is available at deploy/systemd/govconnectx-notification-worker.service; the notification outbox operations guide documents supervised startup and graceful SIGTERM/SIGINT shutdown. A failed cycle records an error state; a subsequent healthy cycle clears it. Heartbeats contain only the worker identifier, worker type, liveness/success timestamps and a sanitized error label.

System administrators can inspect GET /api/v1/admin/notification-worker-health. The endpoint reports each worker as healthy, stale or error, and includes the poll interval and stale threshold (at least 60 seconds or four polling intervals). A worker that has never started is reported as not_seen. Old process IDs may remain as stale records after a restart; records older than 30 days are pruned when a new worker identity first reports. Use a stable NOTIFICATION_WORKER_ID when an operator needs continuity across restarts, and assign a unique value per concurrent worker replica.

This is a worker-liveness signal, not full infrastructure monitoring. Configure deployment-level alerts for API availability, database connectivity, queue age/depth, provider failures, disk/storage health and backup outcomes.

## Delivery states and operator actions

- queued — waiting for first attempt or a scheduled retry.
- sending — claimed by a worker; stale claims are reclaimed after the lock timeout.
- sent — the SMTP relay or Termii accepted the send request. For Termii SMS this is not the same as handset delivery.
- delivered — Termii reported handset delivery.
- failed — permanent provider failure, terminal delivery receipt failure, or exhausted retry budget. This is the dead-letter state.

The system rechecks account activity, current email address, verified phone number and SMS consent immediately before each worker attempt. A queued SMS is dead-lettered rather than sent if the recipient withdraws consent or changes their verified number. Administrator replay performs the same eligibility check. The system classifies SMTP authentication/permanent response errors and Termii HTTP 4xx errors (except timeout/rate-limit retry cases) as non-retryable. Network failures, SMTP temporary responses and Termii 5xx/408/425/429 responses are retryable within the configured attempt budget.

System administrators can inspect masked destinations, provider references, receipt state and failure classification at GET /api/v1/admin/notification-deliveries. After reviewing the cause and correcting the underlying issue, an administrator can explicitly requeue a failed row with POST /api/v1/admin/notification-deliveries/{id}/retry. The action resets the retry budget on the same outbox record and writes an audit event; it does not create a duplicate notification row.

## Deployment and acceptance

1. Store all SMTP and Termii secrets in the deployment secret manager.
2. Apply the current Alembic head before starting the API and worker.
3. Configure the Termii webhook URL and secret key; test signature rejection and a signed delivery event in a non-production account.
4. Send a controlled email and SMS to approved test recipients who have opted in.
5. Confirm the outbox stores the Termii message_id, that the signed webhook changes SMS from sent to delivered, and that failure events appear in the administrator review list.
6. Force a transient and permanent provider failure in a test environment; verify retry/backoff and manual dead-letter requeue.
7. Confirm opt-out and consent withdrawal prevent future SMS enqueue operations.

No provider credentials, production webhook registration, live provider delivery or external receipt event are included in automated CI. Those require deployment configuration and evidence from the real provider account.


## Controlled live provider smoke tests

The opt-in SMTP and Termii tests are documented in
[Live email and SMS provider smoke tests](../testing/LIVE_NOTIFICATION_SMOKE_TESTS.md).
Run them only with dedicated provider credentials and a controlled mailbox or
phone number. The SMS test requires the separate
`GOVCONNECTX_ALLOW_LIVE_SMS_TEST=1` acknowledgement because a real SMS may
incur a charge. These direct adapter tests do not create citizen outbox rows
or bypass the normal consent checks in production dispatch.
