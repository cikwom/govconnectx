"""Fail-closed production deployment preflight.

Run from backend/: python -m scripts.production_preflight

This command performs read-only database/schema checks and small disposable
ClamAV/S3 connectivity probes. It never prints configuration values or secrets.
"""
from __future__ import annotations

import hashlib
import os
import sys
import uuid
from pathlib import Path
from typing import Callable


BACKEND_DIR = Path(__file__).resolve().parents[1]


def check_production_mode() -> None:
    if os.getenv("ENVIRONMENT", "").strip().lower() != "production":
        raise RuntimeError("ENVIRONMENT must be production")


def check_http_security_configuration() -> None:
    from app.config import resolve_allowed_hosts, resolve_cors_origins

    resolve_cors_origins("production", os.getenv("CORS_ORIGINS"))
    resolve_allowed_hosts("production", os.getenv("ALLOWED_HOSTS"))


def check_database_and_migrations() -> None:
    from alembic.config import Config
    from alembic.runtime.migration import MigrationContext
    from alembic.script import ScriptDirectory
    from sqlalchemy import text

    from app.database import engine, resolve_database_url

    database_url = resolve_database_url()
    if database_url.lower().startswith("sqlite"):
        raise RuntimeError("production database must not use SQLite")

    migration_config = Config(str(BACKEND_DIR / "alembic.ini"))
    migration_config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    expected_heads = set(ScriptDirectory.from_config(migration_config).get_heads())
    if not expected_heads:
        raise RuntimeError("no Alembic migration head is defined")

    with engine.connect() as connection:
        if connection.execute(text("SELECT 1")).scalar_one() != 1:
            raise RuntimeError("database connectivity check failed")
        current_heads = set(MigrationContext.configure(connection).get_current_heads())

    if current_heads != expected_heads:
        raise RuntimeError("database schema is not at the repository Alembic head")


def check_clamav() -> None:
    from app.services import evidence_storage

    if not evidence_storage.malware_scanner_is_configured():
        raise RuntimeError("CLAMAV_HOST is not configured")
    evidence_storage.scan_bytes(b"GovConnectX production preflight harmless scanner probe")


def check_object_storage() -> None:
    from app.services import evidence_storage

    if not evidence_storage.s3_is_configured():
        raise RuntimeError("private object storage credentials are incomplete")

    key = "preflight-" + uuid.uuid4().hex
    payload = b"GovConnectX production preflight private object storage probe"
    digest = hashlib.sha256(payload).hexdigest()
    stored = False
    try:
        evidence_storage.store_object(key, payload, "application/octet-stream", digest)
        stored = True
        result = evidence_storage.read_object(key)
        body = result["Body"]
        try:
            downloaded = body.read()
        finally:
            body.close()
        if downloaded != payload:
            raise RuntimeError("object storage round-trip content did not match")

        evidence_storage.delete_object(key)
        try:
            evidence_storage.read_object(key)
        except FileNotFoundError:
            stored = False
        else:
            raise RuntimeError("object storage did not remove the preflight object")
    finally:
        # Retry cleanup if deletion failed or the provider left the object behind.
        if stored:
            evidence_storage.delete_object(key)


def _run_check(name: str, check: Callable[[], None]) -> bool:
    try:
        check()
    except Exception as exc:  # noqa: BLE001 - report a safe, non-secret diagnostic
        print(f"FAIL {name}: {type(exc).__name__}; details withheld to protect deployment secrets")
        return False
    print(f"PASS {name}")
    return True


def main() -> int:
    if not _run_check("production environment", check_production_mode):
        return 1

    checks = (
        ("HTTPS CORS and trusted-host allowlists", check_http_security_configuration),
        ("PostgreSQL connectivity and Alembic head", check_database_and_migrations),
        ("ClamAV scanner connectivity and clean scan", check_clamav),
        ("private object storage write/read/delete", check_object_storage),
    )
    results = [_run_check(name, check) for name, check in checks]
    if not all(results):
        print("Production preflight failed. Do not route public traffic to this deployment.")
        return 1
    print("Production preflight passed. Complete the manual privacy, bucket-policy, backup and restore checks before release.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
