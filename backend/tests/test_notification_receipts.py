import hashlib
import hmac
import json
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.database import Base, get_db
from app.main import app
from app.models.audit_event import AuditEvent
from app.models.notification_delivery import NotificationDelivery
from app.models.user import User
from app.models.user_preference import UserPreference


class NotificationReceiptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        cls.TestSession = sessionmaker(autocommit=False, autoflush=False, bind=cls.engine)
        Base.metadata.create_all(bind=cls.engine)

        def override_get_db():
            db = cls.TestSession()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.clear()
        cls.client.close()
        cls.engine.dispose()

    def setUp(self):
        db = self.TestSession()
        try:
            db.query(NotificationDelivery).delete()
            db.query(AuditEvent).delete()
            db.query(UserPreference).delete()
            db.query(User).delete()
            citizen = User(
                email="receipt-citizen@example.test",
                full_name="Receipt Citizen",
                password_hash=hash_password("Strong-Test-Password-42"),
                role="citizen",
                is_active=True,
            )
            admin = User(
                email="receipt-admin@example.test",
                full_name="Receipt Admin",
                password_hash=hash_password("Strong-Test-Password-42"),
                role="system_admin",
                is_active=True,
            )
            citizen.phone_number = "+2348012345678"
            citizen.phone_verified_at = datetime.now(timezone.utc)
            db.add_all([citizen, admin])
            db.flush()
            db.add(UserPreference(
                user_id=citizen.id,
                sms_notifications=True,
                sms_consent_at=datetime.now(timezone.utc),
            ))
            db.commit()
            self.citizen_id = citizen.id
            self.admin_headers = {
                "Authorization": "Bearer " + create_access_token(admin.id, admin.role)
            }
        finally:
            db.close()

    def create_delivery(self, *, status="sent", provider_reference="termii-message-123"):
        db = self.TestSession()
        try:
            row = NotificationDelivery(
                recipient_user_id=self.citizen_id,
                channel="sms",
                destination="+2348012345678",
                message="A report was updated.",
                status=status,
                attempts=1,
                max_attempts=5,
                next_attempt_at=datetime.now(timezone.utc),
                provider_reference=provider_reference,
            )
            db.add(row)
            db.commit()
            return row.id
        finally:
            db.close()

    def _post_termii_event(self, payload, secret="webhook-secret"):
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        signature = hmac.new(secret.encode("utf-8"), raw, hashlib.sha512).hexdigest()
        return self.client.post(
            "/api/v1/webhooks/termii/delivery",
            content=raw,
            headers={"X-Termii-Signature": signature, "Content-Type": "application/json"},
        )

    @patch.dict("os.environ", {"TERMII_SECRET_KEY": "webhook-secret"})
    def test_signed_termii_delivery_receipt_marks_sms_delivered(self):
        delivery_id = self.create_delivery()
        response = self._post_termii_event({
            "type": "sms",
            "message_id": "termii-message-123",
            "receiver": "2348012345678",
            "status": "Delivered",
        })
        self.assertEqual(response.status_code, 202)
        self.assertTrue(response.json()["matched"])
        db = self.TestSession()
        try:
            row = db.get(NotificationDelivery, delivery_id)
            self.assertEqual(row.status, "delivered")
            self.assertEqual(row.provider_status, "Delivered")
            self.assertIsNotNone(row.receipt_received_at)
        finally:
            db.close()

    @patch.dict("os.environ", {"TERMII_SECRET_KEY": "webhook-secret"})
    def test_late_failure_receipt_cannot_downgrade_confirmed_delivery(self):
        delivery_id = self.create_delivery(status="delivered")
        response = self._post_termii_event({
            "message_id": "termii-message-123",
            "status": "Message Failed",
        })
        self.assertEqual(response.status_code, 202)
        db = self.TestSession()
        try:
            self.assertEqual(db.get(NotificationDelivery, delivery_id).status, "delivered")
        finally:
            db.close()

    @patch.dict("os.environ", {"TERMII_SECRET_KEY": "webhook-secret"})
    def test_invalid_signature_is_rejected(self):
        self.create_delivery()
        response = self.client.post(
            "/api/v1/webhooks/termii/delivery",
            content=b'{"message_id":"termii-message-123","status":"Delivered"}',
            headers={"X-Termii-Signature": "invalid", "Content-Type": "application/json"},
        )
        self.assertEqual(response.status_code, 401)

    @patch.dict("os.environ", {"TERMII_SECRET_KEY": ""})
    def test_webhook_fails_closed_when_secret_is_missing(self):
        response = self.client.post("/api/v1/webhooks/termii/delivery", json={
            "message_id": "termii-message-123",
            "status": "Delivered",
        })
        self.assertEqual(response.status_code, 503)

    @patch.dict("os.environ", {"TERMII_SECRET_KEY": "webhook-secret"})
    def test_unknown_provider_reference_is_acknowledged_without_mutation(self):
        response = self._post_termii_event({
            "message_id": "unknown-message",
            "status": "Delivered",
        })
        self.assertEqual(response.status_code, 202)
        self.assertFalse(response.json()["matched"])


    def test_admin_cannot_requeue_sms_after_consent_is_withdrawn(self):
        delivery_id = self.create_delivery(status="failed", provider_reference=None)
        db = self.TestSession()
        try:
            preference = db.query(UserPreference).filter(UserPreference.user_id == self.citizen_id).one()
            preference.sms_notifications = False
            preference.sms_consent_revoked_at = datetime.now(timezone.utc)
            db.commit()
        finally:
            db.close()

        response = self.client.post(
            f"/api/v1/admin/notification-deliveries/{delivery_id}/retry",
            headers=self.admin_headers,
        )
        self.assertEqual(response.status_code, 409)
        self.assertIn("consent", response.json()["detail"].lower())
        db = self.TestSession()
        try:
            self.assertEqual(db.get(NotificationDelivery, delivery_id).status, "failed")
        finally:
            db.close()

    def test_admin_can_requeue_failed_delivery_and_audit_action(self):
        delivery_id = self.create_delivery(status="failed", provider_reference=None)
        db = self.TestSession()
        try:
            row = db.get(NotificationDelivery, delivery_id)
            row.attempts = 5
            row.failure_type = "delivery_receipt"
            row.last_error = "Message Failed"
            db.commit()
        finally:
            db.close()

        response = self.client.post(
            f"/api/v1/admin/notification-deliveries/{delivery_id}/retry",
            headers=self.admin_headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "queued")
        db = self.TestSession()
        try:
            row = db.get(NotificationDelivery, delivery_id)
            self.assertEqual(row.attempts, 0)
            self.assertIsNone(row.failure_type)
            self.assertIsNone(row.last_error)
            self.assertEqual(
                db.query(AuditEvent).filter(AuditEvent.action == "notification.delivery_requeued").count(),
                1,
            )
        finally:
            db.close()

        second = self.client.post(
            f"/api/v1/admin/notification-deliveries/{delivery_id}/retry",
            headers=self.admin_headers,
        )
        self.assertEqual(second.status_code, 409)


if __name__ == "__main__":
    unittest.main()
