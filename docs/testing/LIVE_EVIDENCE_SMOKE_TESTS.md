# Live evidence integration smoke tests

The normal test suite uses mocks to verify the S3 and ClamAV adapter contracts.
These opt-in tests make real network calls and verify that the configured
S3-compatible object store and ClamAV daemon can be reached.

## Safe test setup

1. Create a dedicated, private, disposable test bucket. Do not use a bucket
   containing citizen evidence.
2. Create a narrowly scoped test credential that can only read, write and delete
   objects in that test bucket.
3. Start a test ClamAV daemon reachable from the backend test environment.
4. Configure the same variables used by the application:

   - `OBJECT_STORAGE_BUCKET`
   - `OBJECT_STORAGE_ACCESS_KEY_ID`
   - `OBJECT_STORAGE_SECRET_ACCESS_KEY`
   - `OBJECT_STORAGE_ENDPOINT_URL` (when using an S3-compatible provider)
   - `OBJECT_STORAGE_REGION` (defaults to `auto`)
   - `OBJECT_STORAGE_SERVER_SIDE_ENCRYPTION` (for example `AES256`, if supported)
   - `CLAMAV_HOST`
   - `CLAMAV_PORT` (defaults to `3310`)
   - `CLAMAV_TIMEOUT_SECONDS` (defaults to `10`)

## Run

From the backend directory, with the backend virtual environment active:

```powershell
$env:GOVCONNECTX_RUN_LIVE_EVIDENCE_TESTS = "1"
python -m unittest discover -s tests -p "test_live_evidence_integration.py" -v
Remove-Item Env:GOVCONNECTX_RUN_LIVE_EVIDENCE_TESTS
```

The suite performs a clean-content ClamAV scan and an object-storage
put/read/delete round trip using a unique temporary key. The object is deleted
in a `finally` block. If cleanup fails, remove the `report-evidence/live-smoke-*`
object from the disposable bucket manually.

## What a pass proves — and does not prove

A pass proves connectivity and basic read/write/scan behavior for the exact
credentials, endpoint and scanner host used during that test. It does not prove
bucket policy privacy, provider durability, backup/restore, malware signature
freshness, production capacity, or that the deployed application has the same
environment variables. Those require separate configuration review and
operational evidence. Never commit credentials or place them in chat.
