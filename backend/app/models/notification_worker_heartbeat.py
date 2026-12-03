from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, String

from app.database import Base


class NotificationWorkerHeartbeat(Base):
    __tablename__ = "notification_worker_heartbeats"

    worker_id = Column(String(120), primary_key=True)
    worker_type = Column(String(40), nullable=False, default="notification")
    status = Column(String(16), nullable=False, default="running")
    last_seen_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
    last_success_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(String(300), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
