import os
import struct
import unittest
from unittest.mock import patch

from app.services import evidence_storage


class FakeS3Client:
    def __init__(self):
        self.put_kwargs = None
        self.get_kwargs = None
        self.delete_kwargs = None

    def put_object(self, **kwargs):
        self.put_kwargs = kwargs

    def get_object(self, **kwargs):
        self.get_kwargs = kwargs
        return {"Body": b"stored-evidence"}

    def delete_object(self, **kwargs):
        self.delete_kwargs = kwargs


class FakeClamAVConnection:
    def __init__(self, response=b"stream: OK\\0"):
        self.response = response
        self.sent = []
        self.timeout = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def settimeout(self, timeout):
        self.timeout = timeout

    def sendall(self, payload):
        self.sent.append(payload)

    def recv(self, size):
        response, self.response = self.response, b""
        return response


class EvidenceStorageTests(unittest.TestCase):
    def test_s3_requires_bucket_and_both_credentials(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(evidence_storage.s3_is_configured())
            self.assertFalse(evidence_storage.storage_is_production_ready())

        with patch.dict(os.environ, {
            "OBJECT_STORAGE_BUCKET": "private-evidence",
            "OBJECT_STORAGE_ACCESS_KEY_ID": "access",
        }, clear=True):
            self.assertFalse(evidence_storage.s3_is_configured())

    def test_production_storage_readiness_requires_scanner(self):
        config = {
            "OBJECT_STORAGE_BUCKET": "private-evidence",
            "OBJECT_STORAGE_ACCESS_KEY_ID": "access",
            "OBJECT_STORAGE_SECRET_ACCESS_KEY": "secret",
        }
        with patch.dict(os.environ, config, clear=True):
            self.assertFalse(evidence_storage.storage_is_production_ready())

        with patch.dict(os.environ, {**config, "CLAMAV_HOST": "clamav.internal"}, clear=True):
            self.assertTrue(evidence_storage.storage_is_production_ready())

    def test_upload_uses_private_bucket_key_content_type_digest_and_encryption(self):
        fake_s3 = FakeS3Client()
        config = {
            "OBJECT_STORAGE_BUCKET": "private-evidence",
            "OBJECT_STORAGE_ACCESS_KEY_ID": "access",
            "OBJECT_STORAGE_SECRET_ACCESS_KEY": "secret",
            "OBJECT_STORAGE_SERVER_SIDE_ENCRYPTION": "AES256",
        }
        with patch.dict(os.environ, config, clear=True):
            with patch.object(evidence_storage.boto3, "client", return_value=fake_s3):
                evidence_storage.store_object("a" * 32, b"image-bytes", "image/png", "digest-value")

        self.assertEqual(fake_s3.put_kwargs["Bucket"], "private-evidence")
        self.assertEqual(fake_s3.put_kwargs["Key"], "report-evidence/" + ("a" * 32))
        self.assertEqual(fake_s3.put_kwargs["Body"], b"image-bytes")
        self.assertEqual(fake_s3.put_kwargs["ContentType"], "image/png")
        self.assertEqual(fake_s3.put_kwargs["Metadata"], {"sha256": "digest-value"})
        self.assertEqual(fake_s3.put_kwargs["ServerSideEncryption"], "AES256")
        self.assertNotIn("ACL", fake_s3.put_kwargs)

    def test_read_and_delete_use_the_same_private_object_key(self):
        fake_s3 = FakeS3Client()
        config = {
            "OBJECT_STORAGE_BUCKET": "private-evidence",
            "OBJECT_STORAGE_ACCESS_KEY_ID": "access",
            "OBJECT_STORAGE_SECRET_ACCESS_KEY": "secret",
        }
        with patch.dict(os.environ, config, clear=True):
            with patch.object(evidence_storage.boto3, "client", return_value=fake_s3):
                result = evidence_storage.read_object("b" * 32)
                evidence_storage.delete_object("b" * 32)

        expected = {"Bucket": "private-evidence", "Key": "report-evidence/" + ("b" * 32)}
        self.assertEqual(fake_s3.get_kwargs, expected)
        self.assertEqual(fake_s3.delete_kwargs, expected)
        self.assertEqual(result["Body"], b"stored-evidence")

    def test_missing_scanner_is_allowed_in_development_but_rejected_in_production(self):
        with patch.dict(os.environ, {"ENVIRONMENT": "development"}, clear=True):
            evidence_storage.scan_bytes(b"safe-test-data")

        with patch.dict(os.environ, {"ENVIRONMENT": "production"}, clear=True):
            with self.assertRaises(evidence_storage.StorageNotConfigured):
                evidence_storage.scan_bytes(b"safe-test-data")

    def test_clamav_instream_protocol_accepts_clean_response(self):
        connection = FakeClamAVConnection(b"stream: OK\\0")
        with patch.dict(os.environ, {
            "ENVIRONMENT": "production",
            "CLAMAV_HOST": "clamav.internal",
            "CLAMAV_PORT": "3310",
        }, clear=True):
            with patch.object(evidence_storage.socket, "create_connection", return_value=connection):
                evidence_storage.scan_bytes(b"safe-test-data")

        self.assertEqual(connection.sent[0], b"zINSTREAM\\0")
        self.assertEqual(connection.sent[-1], struct.pack("!I", 0))
        self.assertEqual(connection.timeout, 10.0)

    def test_clamav_infected_response_rejects_the_upload(self):
        connection = FakeClamAVConnection(b"stream: Eicar-Test-Signature FOUND\\0")
        with patch.dict(os.environ, {
            "ENVIRONMENT": "production",
            "CLAMAV_HOST": "clamav.internal",
        }, clear=True):
            with patch.object(evidence_storage.socket, "create_connection", return_value=connection):
                with self.assertRaisesRegex(ValueError, "did not pass malware scanning"):
                    evidence_storage.scan_bytes(b"infected-test-data")

    def test_clamav_unavailable_fails_closed(self):
        with patch.dict(os.environ, {
            "ENVIRONMENT": "production",
            "CLAMAV_HOST": "clamav.internal",
        }, clear=True):
            with patch.object(evidence_storage.socket, "create_connection", side_effect=OSError("connection refused")):
                with self.assertRaisesRegex(evidence_storage.StorageNotConfigured, "unavailable"):
                    evidence_storage.scan_bytes(b"safe-test-data")


if __name__ == "__main__":
    unittest.main()
