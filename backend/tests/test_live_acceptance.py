"""Opt-in live API acceptance flow for a disposable GovConnectX environment.

This test creates a unique citizen and report. It must never target production
or a database containing real citizen data.
"""
import os
import unittest
import uuid
from urllib.parse import urlsplit

import httpx


LIVE_ENABLED = os.getenv("GOVCONNECTX_RUN_LIVE_ACCEPTANCE", "").strip().lower() in {
    "1", "true", "yes"
}
CONFIRMATION = "DISPOSABLE_DATABASE"


@unittest.skipUnless(
    LIVE_ENABLED,
    "set GOVCONNECTX_RUN_LIVE_ACCEPTANCE=1 to run live backend acceptance",
)
class LiveBackendAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base_url = os.getenv("GOVCONNECTX_API_BASE_URL", "").strip().rstrip("/")
        confirmation = os.getenv("GOVCONNECTX_LIVE_ACCEPTANCE_CONFIRM", "")
        if not cls.base_url:
            raise unittest.SkipTest("GOVCONNECTX_API_BASE_URL is not configured")
        if confirmation != CONFIRMATION:
            raise unittest.SkipTest(
                "set GOVCONNECTX_LIVE_ACCEPTANCE_CONFIRM=DISPOSABLE_DATABASE only for an isolated test database"
            )
        parsed = urlsplit(cls.base_url)
        if not parsed.scheme or not parsed.netloc or parsed.path not in ("", "/"):
            raise unittest.SkipTest("GOVCONNECTX_API_BASE_URL must be an origin without a path")
        if parsed.scheme != "https" and parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
            raise RuntimeError("Refusing to send live acceptance credentials over non-local HTTP")

    def test_citizen_can_register_sign_in_create_and_read_a_report(self):
        run_id = uuid.uuid4().hex
        email = f"live-acceptance-{run_id}@example.test"
        password = f"Live-Acceptance-{run_id}"
        title = f"Live acceptance report {run_id}"

        with httpx.Client(base_url=self.base_url, timeout=20.0, follow_redirects=False) as client:
            registered = client.post(
                "/api/v1/auth/register",
                json={
                    "email": email,
                    "full_name": "GovConnectX Live Acceptance",
                    "password": password,
                },
            )
            self.assertEqual(registered.status_code, 201, registered.text[:500])

            signed_in = client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": password},
            )
            self.assertEqual(signed_in.status_code, 200, signed_in.text[:500])
            access_token = signed_in.json().get("access_token")
            self.assertTrue(access_token)
            headers = {"Authorization": f"Bearer {access_token}"}

            created = client.post(
                "/api/v1/reports",
                headers=headers,
                json={
                    "title": title,
                    "description": "Automated live acceptance fixture; safe to remove with the disposable database.",
                    "category": "Environment",
                    "latitude": 6.5,
                    "longitude": 3.3,
                    "incident_state_code": "NG025",
                    "incident_lga_code": "NG025011",
                },
            )
            self.assertEqual(created.status_code, 201, created.text[:500])
            report_id = created.json().get("id")
            self.assertIsNotNone(report_id)

            retrieved = client.get(f"/api/v1/reports/{report_id}", headers=headers)
            self.assertEqual(retrieved.status_code, 200, retrieved.text[:500])
            self.assertEqual(retrieved.json()["id"], report_id)
            self.assertEqual(retrieved.json()["title"], title)
            self.assertEqual(retrieved.json()["incident_state_code"], "NG025")
            self.assertEqual(retrieved.json()["incident_lga_code"], "NG025011")


if __name__ == "__main__":
    unittest.main()
