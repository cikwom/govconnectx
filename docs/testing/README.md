# GovConnectX testing hub

This folder is the permanent home for repeatable quality checks. Keep the checklists with the code so we can rerun them after future changes, before merges, and before releases.

## Documents

- [Manual regression checklist](MANUAL_REGRESSION_CHECKLIST.md) — repeatable browser/API checks across citizen, official, department and admin workflows.
- [Pull request and release gate](RELEASE_GATE.md) — the checks required before a PR is considered ready to merge or a release is considered ready.
- [Test evidence log](TEST_EVIDENCE.md) — dated record of automated results and manual runs. A test is not marked passed until it has actually been run.

## Local test commands

From the repository root:

Backend (Python unittest suite):
```bash
cd backend
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Frontend build and static checks:
```bash
cd frontend
npm ci
npm run check:translations
npm run check:accessibility
npm run typecheck
npm run build
```

Browser end-to-end checks (requires Chromium):
```bash
cd frontend
npm install --no-save @playwright/test
npx playwright install chromium
npm run test:e2e
```
The Playwright suite uses mocked API fixtures. It covers citizen registration/sign-in/report submission and administrator account lifecycle actions. See [TEST_EVIDENCE.md](TEST_EVIDENCE.md) for the latest CI runs and checks that remain NOT RUN.

Run backend and frontend in separate terminals for browser checks. See the root README for environment setup.

## Rules for recording results

1. Record the branch and commit SHA tested.
2. Mark each check **PASS**, **FAIL**, or **NOT RUN**. Never infer a pass from code review or from a different commit's CI.
3. For failures, record the exact reproduction steps, expected result, actual result, and relevant log/error.
4. Re-run affected checks after a fix.
5. Keep test accounts and evidence fixtures non-production and free of real citizen personal data.
6. Do not commit secrets, access tokens, private evidence files, or real user data.

## Current baseline

Latest observed main commit: `58cd85f0b2991d9523e350a0893cf2cec10dcfe6` (PR #100). All four reported GitHub Actions checks on that exact merge commit passed. PRs #88–#94 completed the Community Connect phases; PRs #95–#100 added reliability and UX polish. See [TEST_EVIDENCE.md](TEST_EVIDENCE.md) for the merged PR record and exact check results.

The Playwright suite uses mocked API fixtures. Live-backend integration, production infrastructure/provider checks and manual accessibility acceptance remain NOT RUN.

## Geographical Zones Phase 2 test coverage

The current Phase 2 branch adds automated regression coverage for department geographic scopes, State/LGA validation, staff access boundaries, category-based auto-routing, ambiguous routing to the national triage queue, and the national zone → State → LGA report summary. See the Phase 2 checkpoint in the root [README](../../README.md) and record only the latest completed CI results in [TEST_EVIDENCE.md](TEST_EVIDENCE.md). The Admin Geographic Operations panel is now implemented. Windows browser regression is still pending; do not mark it passed until tested.


## Current baseline — 21 November 2026

PR #74 is merged at main commit `0b2bc05491194998e23aa2cd293fee43a4b697ea`. Post-merge full CI, backend tests (104 tests) and frontend build passed; the Chromium browser suite passed 10 tests. These browser tests use mocked API fixtures. Live-backend integration, production infrastructure/provider checks and manual accessibility acceptance remain outstanding. See the latest PR #74 entry in [TEST_EVIDENCE.md](TEST_EVIDENCE.md) and the [release gate](RELEASE_GATE.md).
