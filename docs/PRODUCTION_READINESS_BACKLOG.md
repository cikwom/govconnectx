# GovConnectX — Production Readiness Backlog

**Updated:** 3 December 2026  
**Status:** Deferred follow-up work — track and complete in dedicated implementation phases  
**Current baseline:** `main` at `8123b334750e56db63de3e87087e558e824e863c` (PR #114)

Community Connect implementation phases 1–6 and moderation follow-up are merged (PRs #88–#94). Dashboard, feed, notifications, admin, mobile and Playwright improvements are also merged (PRs #95–#100). Production-readiness implementation batches are now recorded in PRs #101–#109 and #111–#112 and #114. The checklist below remains open where deployment configuration, live provider evidence, or an operator-run recovery drill is still required.

This file deliberately separates production-readiness work from the current documentation checkpoint. The items below are not claimed to be completed merely because automated CI is green.

## Merged implementation evidence (3 December 2026)

The following repository-level work is merged into main:

- PR #101 — refreshed testing checkpoint and validation notes.
- PR #102 — S3-compatible storage and ClamAV adapter contract tests.
- PR #103 — opt-in live evidence integration smoke tests for a real S3-compatible store and ClamAV daemon. They remain skipped unless explicitly enabled with deployment-specific services and credentials.
- PR #104 — PostgreSQL custom-format backup and guarded restore scripts, script tests and an operator runbook. This does not provision a managed database, schedule backups, or substitute for a restore drill.
- PR #105 — structured SMTP/Termii outcomes, Termii message references, HMAC-SHA512-verified delivery-report webhook, Alembic revision 20261203_0009, failure classification and audited administrator dead-letter replay.
- PR #106 — revalidation of account activity, current destination, verified phone number and SMS consent before each outbox attempt and administrator replay.
- PR #107 — refreshed the production-readiness baseline and separated merged implementation from live deployment tasks.
- PR #108 — production host/CORS allowlists, trusted-host validation, security headers and cross-account/distributed login throttling.
- PR #109 — Alembic-owned production startup migrations, fresh-database baseline bootstrap and versioned legacy schema/geography extensions (revision 20261204_0010).
- PR #111 — opt-in live backend acceptance smoke test for citizen registration, login, report creation and authenticated retrieval against a disposable database.
- PR #112 — keyboard navigation and narrow-viewport accessibility smoke tests plus a manual accessibility acceptance checklist.
- PR #114 — PostgreSQL 16 CI migration and real backup/restore roundtrip, plus a fix for password-file line endings in the backup connection helper.

These changes provide tested implementation and operator guidance. They do not prove that production SMTP/Termii credentials are installed, a Termii webhook is registered, a supervised worker is running, database/media backup schedules exist, or a real restoration/provider-delivery exercise has succeeded. PR #109 makes Alembic the production schema authority, but existing production databases still need a controlled upgrade and post-migration verification.

## Priority 1 — Production infrastructure and recovery

- [ ] Select and configure managed PostgreSQL for the target deployment.
- [ ] Verify schema migrations, migration ordering, rollback/recovery procedure and connection security.
- [ ] Configure private, durable object storage for report evidence; enforce least-privilege access and signed/controlled retrieval.
- [ ] Integrate and verify real malware scanning, quarantine and safe failure behavior for uploaded evidence.
- [ ] Define file size/type limits, quotas, retention, deletion and audit requirements.
- [ ] Configure automated database and media backups.
- [ ] Perform and document a successful restoration drill, including media-to-record consistency.
- [ ] Add production health monitoring, alerting, logs and incident/rollback procedures.

## Priority 2 — Real email and SMS delivery

- [ ] Configure production SMTP credentials and sender/domain verification.
- [ ] Configure the SMS provider (Termii or approved alternative) and validate consent enforcement before every send.
- [ ] Deploy and supervise a separate notification worker.
- [ ] Implement provider delivery receipts/webhooks and reconcile delivery states.
- [ ] Classify transient versus permanent failures and implement bounded retries/backoff.
- [ ] Provide administrator review and safe replay for dead-letter notifications.
- [ ] Test opt-out, consent withdrawal, duplicate prevention, rate limits and provider outage behavior.
- [ ] Verify templates and delivery behavior for English, Hausa, Yorùbá and Igbo.

## Priority 3 — Security, privacy and governance

- [ ] Review frontend token/session storage and harden session lifecycle, expiry and logout.
- [ ] Run API authorization tests across citizen, official, supervisor, department-admin, field-officer and system-admin roles.
- [ ] Test cross-department and cross-geography access denial, including direct object-ID access.
- [ ] Complete external security/penetration testing and remediate findings.
- [ ] Verify HTTPS, production secrets, exact CORS allowlists, rate limits and secure headers.
- [ ] Define data retention/deletion schedules for accounts, reports, evidence, notifications and audit records.
- [ ] Complete privacy impact and data-flow review; document processors and incident response.
- [ ] Obtain qualified Nigerian privacy/legal review and confirm operator identity, privacy contact and lawful authority to use any official identity or branding.
- [ ] Verify repository branch protection and required status checks.

## Priority 4 — Accessibility, localization and geographic data

- [ ] Perform keyboard-only testing of citizen, staff and admin workflows.
- [ ] Test with screen readers on supported desktop and mobile combinations.
- [ ] Test 200% and 400% zoom, narrow viewports, contrast and forced-colors modes.
- [ ] Complete native-speaker review of Hausa, Yorùbá and Igbo translations, including pluralization and form validation.
- [ ] Validate authoritative State, LGA, Ward and Community datasets and record provenance/update ownership.
- [ ] Verify jurisdiction assignment and report routing with representative real-world test locations.
- [ ] Test reports submitted outside a user's home jurisdiction and verify correct triage/permissions.

## Priority 5 — Live acceptance and operational readiness

- [ ] Run live-backend end-to-end tests with a disposable test database and test identities.
- [ ] Cover registration, login, report submission, evidence upload, comments, routing, assignment, staff invitations, account enforcement and audit history.
- [ ] Exercise notification provider success, retry, permanent failure and outage paths.
- [ ] Test concurrent actions, duplicate submissions, idempotency and recovery after worker/API restart.
- [ ] Complete mobile browser regression on supported devices.
- [ ] Prepare deployment, rollback, backup restoration and incident runbooks.
- [ ] Obtain explicit release sign-off; do not describe the system as production-ready until all launch-critical checks are evidenced.

## Current verified automated baseline

The latest observed main commit is `c027b3f9a641827aa04c5f0e8cf6e14c612fe552` (PR #109). All four GitHub Actions checks on that exact merge commit completed successfully: backend syntax/tests, backend-tests, frontend-build, and frontend typecheck/production build.

Earlier recorded post-merge evidence for PR #74 remains historical, not the current baseline. Browser E2E tests use mocked API fixtures; they do not establish live-backend persistence, real provider delivery, production storage, security penetration coverage or manual accessibility acceptance.

## Suggested execution order

1. Live-backend integration baseline and test data.
2. Database, private evidence storage, malware scanning and backup/restore.
3. Email/SMS workers, receipts, retry and dead-letter operations.
4. Security/privacy review and remediation.
5. Manual accessibility, localization and geography acceptance.
6. Production runbooks and release sign-off.

Update this file as each item is implemented and attach links to pull requests, workflow runs, test reports or restoration evidence. Keep unfinished items checked as open; never mark them complete based only on design documentation.
