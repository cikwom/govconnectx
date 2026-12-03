"""Opt-in smoke tests against real S3-compatible storage and ClamAV.

These tests are skipped in ordinary CI. Run them only with a disposable test
bucket and a reachable test ClamAV daemon; never point them at user evidence.
"""
import os
import unittest
import uuid

from app.services import evidence_storage


LIVE_ENABLED = os.getenv("GOVCONNECTX_RUN_LIVE_EVIDENCE_TESTS", "").strip().lower() in {
    "1", "true", "yes"
}


@unittest.skipUnless(LIVE_ENABLED, "set GOVCONNECTX_RUN_LIVE_EVIDENCE_TESTS=1 to run live integration tests")
class LiveEvidenceIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        missing = []
        if not evidence_storage.s3_is_configured():
            missing.append("OBJECT_STORAGE_BUCKET / OBJECT_STORAGE_ACCESS_KEY_ID / OBJECT_STORAGE_SECRET_ACCESS_KEY")
        if not evidence_storage.malware_scanner_is_configured():
            missing.append("CLAMAV_HOST")
        if missing:
            raise unittest.SkipTest("Missing live integration configuration: " + ", ".join(missing))

    def test_real_clamav_accepts_a_clean_stream(self):
        evidence_storage.scan_bytes(b"GovConnectX harmless evidence scanner connectivity check")

    def test_real_object_storage_put_get_delete_round_trip(self):
        key = "live-smoke-" + uuid.uuid4().hex
        payload = b"GovConnectX private evidence storage connectivity check"
        digest = __import__("hashlib").sha256(payload).hexdigest()
        try:
            evidence_storage.store_object(key, payload, "application/octet-stream", digest)
            stored = evidence_storage.read_object(key)
            body = stored["Body"]
            try:
                self.assertEqual(body.read(), payload)
            finally:
                body.close()
        finally:
            evidence_storage.delete_object(key)


if __name__ == "__main__":
    unittest.main()
