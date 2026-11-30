from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.dependencies import get_current_user
from app.database import get_db
from app.models.audit_event import record_audit_event
from app.models.community_content_report import CommunityContentReport
from app.models.community_discussion import CommunityPost, CommunityPostComment
from app.models.user import User

router = APIRouter(prefix="/api/v1/community-moderation", tags=["Community moderation"])
MODERATOR_ROLES = {"department_admin", "supervisor", "system_admin"}
REPORT_REASONS = {"spam", "harassment", "misinformation", "inappropriate", "personal_information", "other"}

class ContentReportCreate(BaseModel):
    target_type: str = Field(pattern="^(post|comment)$")
    target_id: int = Field(gt=0)
    reason: str = Field(min_length=2, max_length=40)
    details: str | None = Field(default=None, max_length=1000)

class ContentModerationUpdate(BaseModel):
    is_hidden: bool
    reason: str = Field(min_length=5, max_length=500)


class ReportReview(BaseModel):
    status: str = Field(pattern="^(actioned|dismissed)$")
    moderator_note: str = Field(min_length=5, max_length=1000)

def _target_or_404(db: Session, target_type: str, target_id: int):
    target = db.query(CommunityPost if target_type == "post" else CommunityPostComment).filter(
        (CommunityPost if target_type == "post" else CommunityPostComment).id == target_id
    ).first()
    if target is None:
        raise HTTPException(status_code=404, detail="Community content not found")
    return target

def _require_moderator(actor: User):
    if actor.role not in MODERATOR_ROLES:
        raise HTTPException(status_code=403, detail="Community moderation permission required")

@router.post("/reports", status_code=201)
def report_community_content(payload: ContentReportCreate, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    reason = payload.reason.strip().lower()
    if reason not in REPORT_REASONS:
        raise HTTPException(status_code=422, detail="Choose a valid report reason")
    target = _target_or_404(db, payload.target_type, payload.target_id)
    if getattr(target, "is_hidden", False):
        raise HTTPException(status_code=404, detail="Community content not found")
    if target.author_user_id == actor.id:
        raise HTTPException(status_code=409, detail="You cannot report your own content")
    existing = db.query(CommunityContentReport).filter(
        CommunityContentReport.reporter_user_id == actor.id,
        CommunityContentReport.target_type == payload.target_type,
        CommunityContentReport.target_id == payload.target_id,
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="You have already reported this content")
    item = CommunityContentReport(target_type=payload.target_type, target_id=payload.target_id,
        reporter_user_id=actor.id, reason=reason,
        details=payload.details.strip() if payload.details and payload.details.strip() else None)
    db.add(item)
    db.flush()
    record_audit_event(db, actor_user_id=actor.id, action="community.content_reported",
        entity_type=f"community_{payload.target_type}", entity_id=payload.target_id,
        summary="A citizen reported community content for moderator review",
        details={"report_id": item.id, "reason": reason})
    db.commit()
    db.refresh(item)
    return {"id": item.id, "status": item.status, "message": "Your report was sent privately to the moderation team."}

@router.get("/reports")
def list_community_content_reports(status_filter: str = Query(default="open", alias="status", pattern="^(open|actioned|dismissed|all)$"),
    limit: int = Query(default=50, ge=1, le=100), db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    _require_moderator(actor)
    query = db.query(CommunityContentReport).order_by(CommunityContentReport.created_at.desc())
    if status_filter != "all":
        query = query.filter(CommunityContentReport.status == status_filter)
    items = []
    for report in query.limit(limit).all():
        target = _target_or_404(db, report.target_type, report.target_id)
        post = target if report.target_type == "post" else db.query(CommunityPost).filter(CommunityPost.id == target.post_id).first()
        items.append({"id": report.id, "target_type": report.target_type, "target_id": report.target_id,
            "target_body": target.body, "target_author": target.author_user.full_name,
            "community_code": post.community_code if post else None, "reporter": report.reporter.full_name,
            "reason": report.reason, "details": report.details, "status": report.status,
            "created_at": report.created_at, "moderator_note": report.moderator_note})
    return {"items": items}

@router.patch("/reports/{report_id}")
def review_community_content_report(report_id: int, payload: ReportReview, db: Session = Depends(get_db),
    actor: User = Depends(get_current_user)):
    _require_moderator(actor)
    report = db.query(CommunityContentReport).filter(CommunityContentReport.id == report_id).with_for_update().first()
    if report is None:
        raise HTTPException(status_code=404, detail="Community report not found")
    if report.status != "open":
        raise HTTPException(status_code=409, detail="This report has already been reviewed")
    target = _target_or_404(db, report.target_type, report.target_id)
    if payload.status == "actioned":
        target.is_hidden = True
        target.moderated_by_user_id = actor.id
        target.moderated_at = datetime.now(timezone.utc)
    report.status = payload.status
    report.reviewed_by_user_id = actor.id
    report.reviewed_at = datetime.now(timezone.utc)
    report.moderator_note = payload.moderator_note.strip()
    record_audit_event(db, actor_user_id=actor.id, action="community.content_report_reviewed",
        entity_type=f"community_{report.target_type}", entity_id=report.target_id,
        summary="A moderator reviewed a community content report",
        details={"report_id": report.id, "decision": payload.status, "note": report.moderator_note})
    db.commit()
    return {"id": report.id, "status": report.status, "target_hidden": payload.status == "actioned"}


@router.patch("/comments/{comment_id}/moderation")
def moderate_community_comment(comment_id: int, payload: ContentModerationUpdate,
    db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    _require_moderator(actor)
    comment = db.query(CommunityPostComment).filter(CommunityPostComment.id == comment_id).first()
    if comment is None:
        raise HTTPException(status_code=404, detail="Community comment not found")
    comment.is_hidden = payload.is_hidden
    comment.moderated_by_user_id = actor.id
    comment.moderated_at = datetime.now(timezone.utc)
    record_audit_event(db, actor_user_id=actor.id, action="community.comment_moderated",
        entity_type="community_post_comment", entity_id=comment.id,
        summary="A moderator changed the visibility of a community comment",
        details={"hidden": payload.is_hidden, "reason": payload.reason.strip(), "post_id": comment.post_id})
    db.commit()
    return {"id": comment.id, "is_hidden": comment.is_hidden, "moderated_at": comment.moderated_at}
