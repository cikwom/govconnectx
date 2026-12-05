import io
import os
import unittest
from unittest.mock import patch

from scripts import production_preflight


class ProductionPreflightTests(unittest.TestCase):
    def test_production_mode_is_required(self):
        with patch.dict(os.environ, {"ENVIRONMENT": "staging"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "must be production"):
                production_preflight.check_production_mode()

    def test_http_security_configuration_requires_explicit_production_allowlists(self):
        with patch.dict(os.environ, {
            "CORS_ORIGINS": "https://citizens.example.test",
            "ALLOWED_HOSTS": "api.example.test",
        }, clear=True):
            production_preflight.check_http_security_configuration()

        with patch.dict(os.environ, {"CORS_ORIGINS": "*", "ALLOWED_HOSTS": "api.example.test"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "CORS_ORIGINS"):
                production_preflight.check_http_security_configuration()

    def test_clamav_probe_requires_configured_scanner_and_scans_probe(self):
        fake = type("FakeEvidenceStorage", (), {
            "malware_scanner_is_configured": staticmethod(lambda: True),
            "scan_bytes": staticmethod(lambda data: self.assertIn(b"preflight", data)),
        })
        with patch("app.services.evidence_storage", fake):
            production_preflight.check_clamav()

    def test_object_storage_probe_roundtrips_and_verifies_deletion(self):
        state = {"stored": {}, "deleted": []}

        def store(key, data, content_type, digest):
            state["stored"][key] = data

        def read(key):
            if key not in state["stored"]:
                raise FileNotFoundError(key)
            return {"Body": io.BytesIO(state["stored"][key])}

        def delete(key):
            state["deleted"].append(key)
            state["stored"].pop(key, None)

        fake = type("FakeEvidenceStorage", (), {
            "s3_is_configured": staticmethod(lambda: True),
            "store_object": staticmethod(store),
            "read_object": staticmethod(read),
            "delete_object": staticmethod(delete),
        })
        with patch("app.services.evidence_storage", fake):
            production_preflight.check_object_storage()

        self.assertEqual(len(state["deleted"]), 1)
        self.assertEqual(state["stored"], {})

    def test_object_storage_probe_attempts_cleanup_after_read_failure(self):
        deleted = []
        fake = type("FakeEvidenceStorage", (), {
            "s3_is_configured": staticmethod(lambda: True),
            "store_object": staticmethod(lambda *args: None),
            "read_object": staticmethod(lambda key: (_ for _ in ()).throw(OSError("read failed"))),
            "delete_object": staticmethod(lambda key: deleted.append(key)),
        })
        with patch("app.services.evidence_storage", fake):
            with self.assertRaises(OSError):
                production_preflight.check_object_storage()
        self.assertEqual(len(deleted), 1)


if __name__ == "__main__":
    unittest.main()
