import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.database import Base, get_db
from app.main import app
from app.models.notification_worker_heartbeat import NotificationWorkerHeartbeat
from app.models.user import User
from app.services.worker_heartbeat import record_worker_heartbeat


class NotificationWorkerHealthTests(unittest.TestCase):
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
            db.query(NotificationWorkerHeartbeat).delete()
            db.query(User).delete()
            admin = User(
                email="worker-health-admin@example.test",
                full_name="Worker Health Admin",
                password_hash=hash_password("Strong-Test-Password-42"),
                role="system_admin",
                is_active=True,
            )
            db.add(admin)
            db.commit()
            self.headers = {
                "Authorization": "Bearer " + create_access_token(admin.id, admin.role)
            }
        finally:
            db.close()

    def test_health_endpoint_reports_not_seen_when_worker_has_never_started(self):
        response = self.client.get(
            "/api/v1/admin/notification-worker-health",
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["overall_status"], "not_seen")
        self.assertEqual(response.json()["summary"]["workers_seen"], 0)

    def test_health_endpoint_distinguishes_healthy_and_stale_workers(self):
        now = datetime.now(timezone.utc)
        db = self.TestSession()
        try:
            db.add_all([
                NotificationWorkerHeartbeat(
                    worker_id="notification-worker-current",
                    worker_type="notification",
                    status="running",
                    last_seen_at=now,
                    last_success_at=now,
                ),
                NotificationWorkerHeartbeat(
                    worker_id="notification-worker-stale",
                    worker_type="notification",
                    status="running",
                    last_seen_at=now - timedelta(minutes=5),
                    last_success_at=now - timedelta(minutes=5),
                ),
            ])
            db.commit()
        finally:
            db.close()

        response = self.client.get(
            "/api/v1/admin/notification-worker-health",
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["overall_status"], "healthy")
        self.assertEqual(payload["summary"]["healthy"], 1)
        self.assertEqual(payload["summary"]["stale"], 1)
        states = {worker["worker_id"]: worker["health"] for worker in payload["workers"]}
        self.assertEqual(states["notification-worker-current"], "healthy")
        self.assertEqual(states["notification-worker-stale"], "stale")

    def test_worker_heartbeat_records_success_and_error_state(self):
        with patch("app.services.worker_heartbeat.SessionLocal", side_effect=lambda: self.TestSession()):
            record_worker_heartbeat("notification-worker-test", status="running")
            record_worker_heartbeat(
                "notification-worker-test",
                status="error",
                last_error="Notification worker cycle failed",
            )

        db = self.TestSession()
        try:
            row = db.get(NotificationWorkerHeartbeat, "notification-worker-test")
            self.assertIsNotNone(row)
            self.assertEqual(row.status, "error")
            self.assertEqual(row.last_error, "Notification worker cycle failed")
            self.assertIsNotNone(row.last_seen_at)
            self.assertIsNotNone(row.last_success_at)
        finally:
            db.close()


    def test_health_endpoint_reports_recent_worker_cycle_errors(self):
        now = datetime.now(timezone.utc)
        db = self.TestSession()
        try:
            db.add(NotificationWorkerHeartbeat(
                worker_id="notification-worker-error",
                worker_type="notification",
                status="error",
                last_seen_at=now,
                last_success_at=now - timedelta(minutes=2),
                last_error="Notification worker cycle failed",
            ))
            db.commit()
        finally:
            db.close()

        response = self.client.get(
            "/api/v1/admin/notification-worker-health",
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["overall_status"], "degraded")
        self.assertEqual(payload["summary"]["error"], 1)
        self.assertEqual(payload["workers"][0]["health"], "error")
        self.assertEqual(payload["workers"][0]["last_error"], "Notification worker cycle failed")

    def test_new_worker_prunes_heartbeat_records_older_than_thirty_days(self):
        db = self.TestSession()
        try:
            db.add(NotificationWorkerHeartbeat(
                worker_id="notification-worker-expired",
                worker_type="notification",
                status="running",
                last_seen_at=datetime.now(timezone.utc) - timedelta(days=31),
                last_success_at=datetime.now(timezone.utc) - timedelta(days=31),
            ))
            db.commit()
        finally:
            db.close()

        with patch("app.services.worker_heartbeat.SessionLocal", side_effect=lambda: self.TestSession()):
            record_worker_heartbeat("notification-worker-new", status="running")

        db = self.TestSession()
        try:
            self.assertIsNone(db.get(NotificationWorkerHeartbeat, "notification-worker-expired"))
            self.assertIsNotNone(db.get(NotificationWorkerHeartbeat, "notification-worker-new"))
        finally:
            db.close()

    def test_worker_health_endpoint_requires_system_admin(self):
        response = self.client.get("/api/v1/admin/notification-worker-health")
        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
