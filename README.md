# GovConnectX

GovConnectX is a civic reporting and public-service coordination platform for Nigeria. It connects citizens, government departments, agency staff and system administrators through geographically organised report workflows and accountability tools.

## Repository

- `backend/` — Python FastAPI API, SQLAlchemy models, authentication, authorization, report workflows and integrations.
- `frontend/` — React, TypeScript and Vite application.
- `.github/workflows/` — automated backend, frontend and browser checks.
- `docs/testing/` — regression checklists, release gates and dated test evidence.

## Current status — 5 December 2026

**Project:** GovConnectX  
**Repository:** [cikwom/govconnectx](https://github.com/cikwom/govconnectx)  
**Latest observed main commit:** `20e5f7ac6fdedc3cb1d9f603559b1eb897fd3620` — notification worker heartbeat and admin health monitoring (PR #118).

The public Community Connect implementation order is complete through moderation: PRs #88–#94 delivered public State/LGA feeds, public post details and signed-in comments, the post composer with image/video selection, likes/replies/sharing, optional LGA live chat, and reporting/moderation. PRs #95–#100 improved citizen dashboard reliability, Community Connect loading/empty states, notifications, admin usability, mobile navigation/accessibility, and the Playwright dependency.

Subsequent production-readiness implementation batches include private evidence storage and malware-scanning adapter tests (#102), opt-in live storage/scanner smoke tests (#103), guarded PostgreSQL backup/restore tooling (#104), Termii delivery receipts and dead-letter controls (#105), dispatch-time consent revalidation (#106), production host/CORS/security hardening (#108), Alembic-owned migrations (#109), opt-in live-backend acceptance tests (#111), accessibility smoke tests (#112), PostgreSQL migration and backup/restore CI (#114), supervised notification worker shutdown (#116), and worker heartbeat/admin health monitoring (#118).

These are repository implementation and CI capabilities, not proof that production infrastructure, credentials, provider integrations, external monitoring or operational drills are deployed and working.

**Important verification boundary:** The latest observed commit is the PR #118 merge commit. Do not reuse the older PR #100 CI results as evidence for PR #118. Check GitHub Actions on the exact current main commit before recording a passing baseline. The browser suite uses mocked API fixtures unless a test explicitly documents otherwise.

## Completed product areas

- Citizen registration, authentication, dashboards and report submission/tracking.
- Nigerian geographic selection and report routing across zones, States and LGAs.
- Agency, department and field-officer workflows.
- System Admin Command Centre, account controls and audit trails.
- Community Connect public feeds, comments, media composer, likes, replies, sharing, optional LGA chat and moderation.
- Citizen notifications inbox and notification delivery/outbox implementation.
- Accessibility foundations, multilingual interface coverage and light/dark theme.

## Local development

Requirements: Python 3.12+ and Node.js 22+.

Backend setup (Windows PowerShell): from the repository root run `py -3.12 -m venv backend\\.venv`, then `backend\\.venv\\Scripts\\python.exe -m pip install -r backend\\requirements.txt`. Copy `.env.example` to `backend\\.env` and configure local values.

Start the API from `backend/` with `python -m uvicorn app.main:app --reload`. API docs: http://127.0.0.1:8000/docs.

Frontend: open a second terminal, run `cd frontend`, `npm.cmd ci`, then `npm.cmd run dev`. Open http://localhost:5173; sign-in is at http://localhost:5173/login. Use `npm.cmd` if PowerShell blocks `npm.ps1`.

## Automated checks

Backend: from `backend/`, run `python -m unittest discover -s tests -v`.

Frontend: from `frontend/`, run `npm.cmd ci`, `npm.cmd run check:translations`, `npm.cmd run check:accessibility`, `npm.cmd run typecheck`, and `npm.cmd run build`.

Browser suite: from `frontend/`, run `npm.cmd run test:e2e` after installing Playwright Chromium as described in `docs/testing/README.md`.

Record the branch and exact commit SHA tested. Mark each check PASS, FAIL or NOT RUN. Never infer a pass from a different commit or from code review alone.

## Production readiness — remaining work

The following areas remain open until supported by real deployment evidence:

1. **Live-backend acceptance:** Run end-to-end tests against a disposable, configured backend/database across citizen, agency, field-officer and admin roles. Cover authentication, reports, geographic authorization, community actions, moderation, evidence access, account enforcement and audit history.
2. **Database and recovery:** Verify managed PostgreSQL provisioning, controlled Alembic upgrade of the target database, connection security, scheduled backups, retention and an operator-run restore drill. PR #114's CI restore roundtrip is not a production restore drill.
3. **Private evidence storage:** Configure durable private object storage, least-privilege access, real malware scanning/quarantine, upload limits, retention/deletion and media backup/restore. Do not enable public production evidence uploads until these safeguards are configured and verified.
4. **Notifications:** Configure real SMTP and Termii credentials, sender verification and delivery webhook registration; deploy and supervise the notification worker; verify real delivery receipts, retries, consent withdrawal, outage handling and dead-letter review. Merged adapters and tests do not mean provider delivery is live.
5. **Security:** Verify production HTTPS, exact host/CORS allowlists, secrets, rate limits and trusted proxy configuration; harden frontend token/session lifecycle; test authorization and cross-tenant/geographic access; arrange external security testing.
6. **Operations:** Configure production monitoring and alerting for API, database, worker, queue age, providers, storage and backups. Define incident response, rollback and recovery runbooks.
7. **Privacy and governance:** Complete retention/deletion and data-flow reviews, confirm operator identity and privacy contact, and obtain qualified Nigerian privacy/legal review. Do not imply government endorsement without formal authorization.
8. **Accessibility and localization:** Complete manual keyboard, screen-reader, 200%/400% zoom, contrast and mobile checks; obtain native-speaker review of Hausa, Yorùbá and Igbo.
9. **Geography and routing:** Verify authoritative State/LGA/Ward/Community datasets, provenance, jurisdiction boundaries and representative routing outcomes.
10. **Repository controls:** Verify GitHub branch protection and required status checks rather than assuming they are enabled.

## Project records

- [Development checkpoint](GOVCONNECT_PROGRESS.md)
- [Testing hub](docs/testing/README.md)
- [Manual regression checklist](docs/testing/MANUAL_REGRESSION_CHECKLIST.md)
- [Pull request and release gate](docs/testing/RELEASE_GATE.md)
- [Test evidence log](docs/testing/TEST_EVIDENCE.md)
- [Geographical zones handoff](docs/GEOGRAPHICAL_ZONES_HANDOFF.md)
- [Accountability engine handoff](docs/ACCOUNTABILITY_ENGINE_HANDOFF.md)
- [Citizen services handoff](docs/CITIZEN_SERVICES_HANDOFF.md)
- [Deferred production-readiness backlog](docs/PRODUCTION_READINESS_BACKLOG.md)

## Resume instructions — start here every session

We are working on **GovConnectX** in `cikwom/govconnectx`. Continue from the latest `main` commit, not from an old local checkout or an outdated checkpoint.

### Required workflow

1. Inspect the latest `main` commit, merged PRs, open PRs/issues and the exact GitHub Actions results.
2. Read this README, `GOVCONNECT_PROGRESS.md`, `docs/PRODUCTION_READINESS_BACKLOG.md` and `docs/testing/TEST_EVIDENCE.md` before choosing work.
3. Identify the highest-priority unfinished item. Check existing code and tests first; do not rebuild completed features.
4. Work in one dedicated feature branch per implementation batch. Do not commit directly to `main`.
5. Implement the smallest coherent change and add regression, authorization and migration tests as applicable.
6. Run relevant backend, frontend, browser and security checks. Record failures honestly and fix them before proposing a merge.
7. Push the branch and open a PR with scope, test evidence, known gaps and deployment requirements.
8. Merge only when the latest PR head has all required checks passing. Never merge a stale head or a failing/unverified PR.
9. Verify the merge commit and post-merge checks on `main`.
10. Update this README, the development checkpoint, backlog and test evidence after each meaningful batch.

### Immediate next batch

**Audit the current main commit and establish the live-backend acceptance baseline.** First verify PR #118's merge commit checks and update the dated project/test records to the actual state. Then inspect and run the opt-in live-backend acceptance workflow against explicitly disposable infrastructure. Expand coverage for citizen, agency, field-officer and admin journeys only where gaps are found. Do not claim live integration passed unless it has actually run and its evidence is recorded.

After the live-backend baseline, proceed through the remaining production-readiness backlog in this order: managed database and private evidence storage/recovery; real notification-provider and worker operations; security/session hardening; privacy/governance; manual accessibility/localization; final release audit.

**Working sequence:** Inspect → Plan → Implement → Test → Commit → Push → PR → Merge after checks → Verify on main → Update records.

A green CI run, mocked browser test or merged code change alone is not a production-readiness sign-off.
