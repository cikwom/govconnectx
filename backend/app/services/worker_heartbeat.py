import logging
from datetime import datetime, timedelta, timezone

from app.database import SessionLocal
from app.models.notification_worker_heartbeat import NotificationWorkerHeartbeat

logger = logging.getLogger(__name__)


def record_worker_heartbeat(
    worker_id: str,
    *,
    status: str = "running",
    last_error: str | None = None,
) -> None:
    """Persist worker liveness without allowing heartbeat failures to stop delivery."""
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        heartbeat = db.get(NotificationWorkerHeartbeat, worker_id)
        if heartbeat is None:
            # Keep stale process records useful for diagnosis without unbounded table growth.
            db.query(NotificationWorkerHeartbeat).filter(
                NotificationWorkerHeartbeat.last_seen_at < now - timedelta(days=30)
            ).delete(synchronize_session=False)
            heartbeat = NotificationWorkerHeartbeat(
                worker_id=worker_id,
                worker_type="notification",
                status=status,
                last_seen_at=now,
                last_success_at=now if status == "running" else None,
                last_error=(last_error or "")[:300] or None,
            )
            db.add(heartbeat)
        else:
            heartbeat.status = status
            heartbeat.last_seen_at = now
            heartbeat.updated_at = now
            if status == "running":
                heartbeat.last_success_at = now
                heartbeat.last_error = None
            else:
                heartbeat.last_error = (last_error or "Worker cycle failed")[:300]
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Could not persist notification worker heartbeat")
    finally:
        db.close()
