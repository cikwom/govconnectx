# GovConnectX

GovConnectX is a civic reporting and public-service coordination platform for Nigeria. It connects citizens, government departments, agency staff and system administrators through geographically organised report workflows and accountability tools.

## Repository

- `backend/` — Python FastAPI API, SQLAlchemy models, authentication, authorization, report workflows and integrations.
- `frontend/` — React, TypeScript and Vite application.
- `.github/workflows/` — automated backend, frontend and browser checks.
- `docs/testing/` — regression checklists, release gates and dated test evidence.

## Current status — 5 December 2026

**Latest observed main commit:** `ff649f864260cc3903b36b786c283f79b8dfe55b` — production deployment preflight checks (PR #119).

The public Community Connect implementation order is complete through moderation: PRs #88–#94 delivered public State/LGA feeds, public post details and signed-in comments, the post composer with image/video selection, likes/replies/sharing, optional LGA live chat, and reporting/moderation. PRs #95–#100 then improved citizen dashboard reliability, Community Connect loading/empty states, notifications, admin usability, mobile navigation/accessibility, and the Playwright dependency.

The platform now includes citizen, agency/field-officer and admin workflows; geographic report routing; notifications; community publishing and moderation; private evidence-storage and malware-scanning adapters; PostgreSQL backup/restore tooling; notification worker supervision and health reporting; and deployment preflight checks. These are implemented code paths, not a production-readiness certification.

**Verification boundary:** PR #118's exact merge commit had a successful GovConnectX CI run. PR #119 is newer and must be checked on its own exact commit before treating the current main baseline as passing. Do not reuse PR #100 or #118 results as proof for PR #119. Green CI does not establish live-backend or production-provider integration.

## Local development

Requirements: Python 3.12+ and Node.js 22+.

Backend setup (Windows PowerShell): from the repository root run `py -3.12 -m venv backend\.venv`, then `backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt`. Copy `.env.example` to `backend\.env` and configure local values.

Start the API from `backend/` with `python -m uvicorn app.main:app --reload`. API docs: http://127.0.0.1:8000/docs.

Frontend: open a second terminal, run `cd frontend`, `npm.cmd ci`, then `npm.cmd run dev`. Open http://localhost:5173; sign-in is at http://localhost:5173/login. Use `npm.cmd` if PowerShell blocks `npm.ps1`.

## Automated checks

Backend: from `backend/`, run `python -m unittest discover -s tests -v`.

Frontend: from `frontend/`, run `npm.cmd ci`, `npm.cmd run check:translations`, `npm.cmd run check:accessibility`, `npm.cmd run typecheck`, and `npm.cmd run build`.

Browser suite: from `frontend/`, run `npm.cmd run test:e2e` after installing Playwright Chromium as described in `docs/testing/README.md`.

Latest observed main commit: `ff649f864260cc3903b36b786c283f79b8dfe55b` (PR #119). Verify the exact commit's current GitHub Actions results before recording a pass. The automated browser suite uses mocked API fixtures and does not prove live-backend or production integration.

## Production readiness

Do not enable public production evidence uploads until private durable object storage, malware scanning/quarantine, access controls, backup/restore, quotas, retention/deletion and audit requirements are configured and tested.

Before launch, verify managed PostgreSQL and migrations, strong secrets, HTTPS, exact CORS allowlists, rate limiting, SMTP and SMS provider delivery, worker/retry operations, monitoring, backups and a successful restoration drill. Complete API authorization/security review, privacy and retention review, manual accessibility testing and native-speaker translation review.

Frontend session hardening, legal operator/contact details and qualified Nigerian privacy/legal review also remain release considerations. GovConnectX must not be represented as a government agency or endorsed government service without formal authorisation.

## Project records

- [Development checkpoint](GOVCONNECT_PROGRESS.md)
- [Testing hub](docs/testing/README.md)
- [Manual regression checklist](docs/testing/MANUAL_REGRESSION_CHECKLIST.md)
- [Pull request and release gate](docs/testing/RELEASE_GATE.md)
- [Test evidence log](docs/testing/TEST_EVIDENCE.md)
- [Geographical zones handoff](docs/GEOGRAPHICAL_ZONES_HANDOFF.md)
- [Accountability engine handoff](docs/ACCOUNTABILITY_ENGINE_HANDOFF.md)
- [Citizen services handoff](docs/CITIZEN_SERVICES_HANDOFF.md)

## Resume instructions — start here every session

We are working on **GovConnectX** in `cikwom/govconnectx`. Continue from the latest `main` commit, not an old local checkout or outdated checkpoint.

### Required workflow

1. Inspect the latest `main` commit, merged/open PRs, open issues and exact GitHub Actions results.
2. Read this README, `GOVCONNECT_PROGRESS.md`, `docs/PRODUCTION_READINESS_BACKLOG.md` and `docs/testing/TEST_EVIDENCE.md` before choosing work.
3. Identify the highest-priority unfinished item. Inspect existing code and tests first; do not rebuild completed features.
4. Use one dedicated feature branch per batch. Never commit directly to `main`.
5. Implement a focused change and add regression, authorization and migration tests as applicable.
6. Run relevant backend, frontend, browser and security checks. Fix failures before proposing a merge.
7. Push the branch and open a PR documenting scope, test evidence, known gaps and deployment requirements.
8. Merge only when the latest PR head has all required checks passing. Never merge a stale or failing head.
9. Verify the merge commit and post-merge checks on `main`.
10. Update the README, development checkpoint, backlog and test evidence after each meaningful batch.

### Immediate next batch

**Audit the current main commit and establish the live-backend acceptance baseline.** First verify PR #119's exact merge-commit checks and update dated project/test records to the actual repository state. Then inspect and run the opt-in live-backend acceptance workflow against explicitly disposable infrastructure. Expand citizen, agency, field-officer and admin journey coverage only where gaps are found. Do not claim live integration passed unless it actually ran and evidence is recorded.

After that baseline, work through managed PostgreSQL and private evidence storage/recovery; real notification-provider and worker operations; security/session hardening; privacy/governance; manual accessibility/localization; and final release audit.

**Working sequence:** Inspect → Plan → Implement → Test → Commit → Push → PR → Merge after checks → Verify on main → Update records.

A green CI run, mocked browser test or merged code change alone is not a production-readiness sign-off.

- [Deferred production-readiness backlog](docs/PRODUCTION_READINESS_BACKLOG.md)
