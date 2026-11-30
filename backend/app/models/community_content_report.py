from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from app.database import Base

class CommunityContentReport(Base):
    """Private citizen reports against a public post or comment."""
    __tablename__ = "community_content_reports"
    id = Column(Integer, primary_key=True, index=True)
    target_type = Column(String(16), nullable=False, index=True)
    target_id = Column(Integer, nullable=False, index=True)
    reporter_user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    reason = Column(String(40), nullable=False)
    details = Column(Text, nullable=True)
    status = Column(String(16), nullable=False, default="open", index=True)
    reviewed_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    moderator_note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
    reporter = relationship("User", foreign_keys=[reporter_user_id])
    reviewer = relationship("User", foreign_keys=[reviewed_by_user_id])
    __table_args__ = (UniqueConstraint("reporter_user_id", "target_type", "target_id", name="uq_community_content_reporter_target"),)
