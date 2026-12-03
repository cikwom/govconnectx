# Live backend acceptance smoke test

The normal GitHub Actions suite uses isolated SQLite fixtures and mocked browser APIs. This opt-in test exercises a real running GovConnectX API and its configured database through a complete citizen journey:

1. Register a uniquely named test citizen.
2. Sign in and receive a bearer token.
3. Create a report with a valid Nigeria State/LGA pair and coordinates.
4. Retrieve the report through the authenticated detail endpoint and verify persisted fields.

The test creates data and does not delete it. **Use only a disposable staging database with no real citizen records. Never point it at production.**

## Start a disposable environment

- Provision a separate PostgreSQL database for acceptance testing.
- Set ENVIRONMENT=staging (or another non-production value), DATABASE_URL, JWT_SECRET, and the required location/bootstrap configuration.
- Start the backend API and wait for its Alembic startup migrations to complete.
- Ensure the database is reachable and that the test API host is trusted.
- Use a local API URL for local testing, or an HTTPS staging URL. The test refuses remote plain HTTP.

## Run the test

From the backend directory:

    export GOVCONNECTX_RUN_LIVE_ACCEPTANCE=1
    export GOVCONNECTX_API_BASE_URL=https://staging-api.example.gov.ng
    export GOVCONNECTX_LIVE_ACCEPTANCE_CONFIRM=DISPOSABLE_DATABASE
    python -m unittest discover -s tests -p "test_live_acceptance.py" -v

For local development, use GOVCONNECTX_API_BASE_URL=http://127.0.0.1:8000.

The confirmation variable is an intentional guard against accidentally creating test users/reports in a live database. The test is skipped in normal CI unless explicitly enabled. It uses a unique email and report title per run; reset the disposable database after acceptance.

## What a pass proves

A passing run proves that the configured API can register and authenticate a citizen, persist a report in its configured database, and return that report to its owner.

It does not prove:
- real SMTP/Termii delivery or provider webhook registration;
- S3/ClamAV evidence processing (covered by the separate opt-in live evidence smoke tests);
- browser rendering against the live backend;
- backup restoration, production load, penetration-test coverage, or manual accessibility acceptance.

Record the API build/commit, database engine, environment, test time, result, and any failures with the deployment acceptance evidence.
