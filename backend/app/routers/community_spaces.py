from datetime import datetime, timedelta, timezone
import asyncio
import hashlib
import os
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect, status
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

import jwt

from fastapi.security import HTTPAuthorizationCredentials
from app.core.dependencies import bearer_scheme, get_current_user
from app.core.security import decode_access_token
from app.database import get_db
from app.models.audit_event import record_audit_event
from app.models.community_discussion import CommunityMembership, CommunityPost, CommunityPostAttachment, CommunityPostComment, CommunityPostImage, CommunityPostLike, CommunityPostShare
from app.models.community_chat import CommunityChatMessage, LocalGovernmentChatMembership, LocalGovernmentChatMessage
from app.models.location import Community, LocalGovernmentArea, State, Ward
from app.models.report_attachment import ReportAttachment
from app.schemas.report import ReportCreate
from app.models.user import User
from app.services.evidence_storage import StorageNotConfigured, delete_object, is_production_environment, read_object, s3_is_configured, scan_bytes, storage_is_production_ready, store_object

router = APIRouter(prefix="/api/v1/community-spaces", tags=["Community Connect"])

class CommunityLiveConnections:
    def __init__(self):
        self.connections: dict[str, list[tuple[WebSocket, asyncio.AbstractEventLoop]]] = {}

    async def connect(self, community_code: str, websocket: WebSocket):
        await websocket.accept()
        self.connections.setdefault(community_code, []).append((websocket, asyncio.get_running_loop()))

    def disconnect(self, community_code: str, websocket: WebSocket):
        remaining = [
            (connection, loop) for connection, loop in self.connections.get(community_code, [])
            if connection is not websocket
        ]
        if remaining:
            self.connections[community_code] = remaining
        else:
            self.connections.pop(community_code, None)

    async def _send(self, websocket: WebSocket, event: dict):
        try:
            await websocket.send_json(event)
        except Exception:
            # A closed client is removed when its receive loop exits.
            pass

    def broadcast_sync(self, community_code: str, event: dict):
        for websocket, loop in list(self.connections.get(community_code, [])):
            if loop.is_running():
                asyncio.run_coroutine_threadsafe(self._send(websocket, event), loop)


community_live_connections = CommunityLiveConnections()


@router.websocket("/{community_code}/live")
async def community_live_updates(
    websocket: WebSocket,
    community_code: str,
    db: Session = Depends(get_db),
):
    await websocket.accept()
    try:
        auth_message = await asyncio.wait_for(websocket.receive_json(), timeout=10)
        token = auth_message.get("token") if isinstance(auth_message, dict) and auth_message.get("type") == "authenticate" else None
        if not isinstance(token, str) or not token:
            await websocket.close(code=4401)
            return
        payload = decode_access_token(token)
        if payload.get("type") != "access":
            await websocket.close(code=4401)
            return
        user_id = int(payload.get("sub", ""))
        actor = db.query(User).filter(User.id == user_id).first()
        if actor is None or not actor.is_active or payload.get("ver", 0) != actor.token_version:
            await websocket.close(code=4401)
            return
        community = _community_or_404(db, community_code)
        _require_membership(db, community.code, actor.id)
    except asyncio.TimeoutError:
        await websocket.close(code=4401)
        return
    except (jwt.InvalidTokenError, TypeError, ValueError):
        await websocket.close(code=4401)
        return
    except HTTPException as exc:
        await websocket.close(code=4403 if exc.status_code == 403 else 4404)
        return

    db.close()  # Do not hold a database connection for the lifetime of a live socket.
    community_live_connections.connections.setdefault(community.code, []).append(
        (websocket, asyncio.get_running_loop())
    )
    try:
        await websocket.send_json({"type": "connected", "community_code": community.code})
        while True:
            message = await websocket.receive_text()
            if message == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        community_live_connections.disconnect(community.code, websocket)

ANNOUNCEMENT_ROLES = {"official", "department_admin", "supervisor", "system_admin"}
MODERATOR_ROLES = {"department_admin", "supervisor", "system_admin"}
MAX_IMAGE_BYTES = max(1, int(os.getenv("COMMUNITY_IMAGE_MAX_BYTES", str(10 * 1024 * 1024))))
MAX_VIDEO_BYTES = max(1, int(os.getenv("COMMUNITY_VIDEO_MAX_BYTES", str(50 * 1024 * 1024))))
MAX_POST_MEDIA = 4
POST_RATE_WINDOW = timedelta(minutes=10)
MAX_POSTS_PER_WINDOW = 4
MAX_COMMENTS_PER_WINDOW = 8


class PostCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    is_announcement: bool = False


class CommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=2000)
    parent_comment_id: int | None = None


class ModerationUpdate(BaseModel):
    is_hidden: bool


class AuthorSummary(BaseModel):
    id: int
    full_name: str

    model_config = ConfigDict(from_attributes=True)


class PostResponse(BaseModel):
    id: int
    community_code: str
    author_user_id: int
    author: AuthorSummary
    body: str
    is_announcement: bool
    created_at: datetime
    comment_count: int = 0
    like_count: int = 0
    share_count: int = 0
    viewer_has_liked: bool = False
    converted_report_id: int | None = None

    model_config = ConfigDict(from_attributes=True)


class CommentResponse(BaseModel):
    id: int
    post_id: int
    author_user_id: int
    author: AuthorSummary
    body: str
    parent_comment_id: int | None = None
    reply_count: int = 0
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


def _optional_viewer(credentials: HTTPAuthorizationCredentials | None, db: Session):
    if credentials is None: return None
    try:
        payload = decode_access_token(credentials.credentials)
        if payload.get("type") != "access": return None
        user_id = int(payload.get("sub", ""))
    except (jwt.InvalidTokenError, TypeError, ValueError): return None
    user = db.query(User).filter(User.id == user_id).first()
    return user if user and user.is_active and payload.get("ver", 0) == user.token_version else None

def _engagement_summary(db: Session, post_id: int, viewer: User | None = None):
    return {"like_count": db.query(CommunityPostLike).filter(CommunityPostLike.post_id == post_id).count(),
            "share_count": db.query(CommunityPostShare).filter(CommunityPostShare.post_id == post_id).count(),
            "viewer_has_liked": bool(viewer and db.query(CommunityPostLike).filter(CommunityPostLike.post_id == post_id, CommunityPostLike.user_id == viewer.id).first())}

def _community_or_404(db: Session, community_code: str) -> Community:
    community = db.query(Community).filter(Community.code == community_code.upper(), Community.is_active.is_(True)).first()
    if community is None:
        raise HTTPException(status_code=404, detail="Community not found or inactive")
    return community


def _membership_or_none(db: Session, community_code: str, user_id: int):
    return db.query(CommunityMembership).filter(
        CommunityMembership.community_code == community_code,
        CommunityMembership.user_id == user_id,
        CommunityMembership.is_active.is_(True),
    ).first()


def _require_membership(db: Session, community_code: str, user_id: int):
    if _membership_or_none(db, community_code, user_id) is None:
        raise HTTPException(status_code=403, detail="Join this community before posting, commenting, or sharing evidence")


def _enforce_community_rate_limit(db: Session, model, user_id: int, limit: int, label: str, body: str):
    """Bound repeated community publishing without penalising normal conversation."""
    cutoff = datetime.now(timezone.utc) - POST_RATE_WINDOW
    recent = db.query(model).filter(model.author_user_id == user_id, model.created_at >= cutoff)
    if recent.count() >= limit:
        raise HTTPException(status_code=429, detail=f"You have reached the {label} limit. Please wait a few minutes before posting again.")
    if recent.filter(func.lower(model.body) == body.lower()).first() is not None:
        raise HTTPException(status_code=429, detail="You recently published the same text. Please avoid repeated messages.")


def _post_or_404(db: Session, post_id: int) -> CommunityPost:
    post = db.query(CommunityPost).filter(CommunityPost.id == post_id, CommunityPost.is_hidden.is_(False)).first()
    if post is None:
        raise HTTPException(status_code=404, detail="Community post not found")
    return post


def _require_post_author(post: CommunityPost, user_id: int):
    if post.author_user_id != user_id:
        raise HTTPException(status_code=403, detail="Only the post author can add media to this post")


def _post_media_summary(db: Session, post_id: int):
    images = db.query(CommunityPostImage).filter(
        CommunityPostImage.post_id == post_id
    ).order_by(CommunityPostImage.created_at.asc()).all()
    attachments = db.query(CommunityPostAttachment).filter(
        CommunityPostAttachment.post_id == post_id
    ).order_by(CommunityPostAttachment.created_at.asc()).all()
    return {
        "images": [{"id": item.id, "content_type": item.content_type, "original_filename": item.original_filename} for item in images],
        "attachments": [{"id": item.id, "content_type": item.content_type, "original_filename": item.original_filename} for item in attachments],
    }


@router.get("/public-feed")
def list_public_state_lga_feed(
    state_code: str = Query(min_length=2, max_length=12),
    lga_code: str | None = Query(default=None, max_length=16),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Read public community posts by State or LGA without chat/community membership."""
    state = db.query(State).filter(State.code == state_code.strip().upper()).first()
    if state is None:
        raise HTTPException(status_code=404, detail="State not found")
    selected_lga = None
    if lga_code:
        selected_lga = db.query(LocalGovernmentArea).filter(
            LocalGovernmentArea.code == lga_code.strip().upper(),
            LocalGovernmentArea.state_code == state.code,
        ).first()
        if selected_lga is None:
            raise HTTPException(status_code=404, detail="LGA not found in the selected state")

    query = (
        db.query(CommunityPost, LocalGovernmentArea)
        .join(Community, Community.code == CommunityPost.community_code)
        .join(Ward, Ward.code == Community.ward_code)
        .join(LocalGovernmentArea, LocalGovernmentArea.code == Ward.lga_code)
        .filter(
            CommunityPost.is_hidden.is_(False),
            Community.is_active.is_(True),
            Ward.is_active.is_(True),
            LocalGovernmentArea.state_code == state.code,
        )
    )
    if selected_lga is not None:
        query = query.filter(LocalGovernmentArea.code == selected_lga.code)
    rows = query.order_by(
        CommunityPost.is_announcement.desc(),
        CommunityPost.created_at.desc(),
        CommunityPost.id.desc(),
    ).offset(offset).limit(limit).all()

    return [{
        "id": post.id,
        "community_code": post.community_code,
        "author_user_id": post.author_user_id,
        "author": {"id": post.author_user.id, "full_name": post.author_user.full_name},
        "body": post.body,
        "is_announcement": post.is_announcement,
        "created_at": post.created_at,
        "comment_count": db.query(CommunityPostComment).filter(
            CommunityPostComment.post_id == post.id,
            CommunityPostComment.is_hidden.is_(False),
        ).count(),
        **_engagement_summary(db, post.id),
        **_post_media_summary(db, post.id),
        "state_code": state.code,
        "state_name": state.name,
        "lga_code": lga.code,
        "lga_name": lga.name,
    } for post, lga in rows]


@router.get("/public-communities")
def list_public_posting_communities(
    state_code: str = Query(min_length=2, max_length=12),
    lga_code: str = Query(min_length=2, max_length=16),
    db: Session = Depends(get_db),
):
    """Return active posting destinations for an explicitly selected State and LGA."""
    lga = db.query(LocalGovernmentArea).filter(
        LocalGovernmentArea.code == lga_code.strip().upper(),
        LocalGovernmentArea.state_code == state_code.strip().upper(),
    ).first()
    if lga is None:
        raise HTTPException(status_code=404, detail="LGA not found in the selected state")
    rows = (
        db.query(Community, Ward)
        .join(Ward, Ward.code == Community.ward_code)
        .filter(Community.is_active.is_(True), Ward.is_active.is_(True), Ward.lga_code == lga.code)
        .order_by(Community.name.asc())
        .all()
    )
    return [{"code": community.code, "name": community.name, "ward_name": ward.name, "lga_code": lga.code}
            for community, ward in rows]


@router.get("/{community_code}/membership")
def get_community_membership(
    community_code: str, db: Session = Depends(get_db), actor: User = Depends(get_current_user),
):
    community = _community_or_404(db, community_code)
    membership = _membership_or_none(db, community.code, actor.id)
    return {"community_code": community.code, "is_member": membership is not None,
            "joined_at": membership.joined_at if membership else None}


@router.post("/{community_code}/membership", status_code=status.HTTP_200_OK)
def join_community(
    community_code: str, db: Session = Depends(get_db), actor: User = Depends(get_current_user),
):
    community = _community_or_404(db, community_code)
    membership = db.query(CommunityMembership).filter(
        CommunityMembership.community_code == community.code,
        CommunityMembership.user_id == actor.id,
    ).first()
    if membership is None:
        membership = CommunityMembership(community_code=community.code, user_id=actor.id, is_active=True)
        db.add(membership)
    else:
        membership.is_active = True
        membership.joined_at = datetime.now(timezone.utc)
    record_audit_event(db, actor_user_id=actor.id, action="community.member_joined",
        entity_type="community", entity_id=None, summary="A citizen joined a community space",
        details={"community_code": community.code})
    db.commit()
    return {"community_code": community.code, "is_member": True, "joined_at": membership.joined_at}


@router.delete("/{community_code}/membership", status_code=status.HTTP_200_OK)
def leave_community(
    community_code: str, db: Session = Depends(get_db), actor: User = Depends(get_current_user),
):
    community = _community_or_404(db, community_code)
    membership = _membership_or_none(db, community.code, actor.id)
    if membership is not None:
        membership.is_active = False
        record_audit_event(db, actor_user_id=actor.id, action="community.member_left",
            entity_type="community", entity_id=None, summary="A citizen left a community space",
            details={"community_code": community.code})
        db.commit()
    return {"community_code": community.code, "is_member": False}


@router.get("/{community_code}/posts", response_model=list[PostResponse])
def list_community_posts(
    community_code: str,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    community = _community_or_404(db, community_code)
    posts = (
        db.query(CommunityPost)
        .filter(CommunityPost.community_code == community.code, CommunityPost.is_hidden.is_(False))
        .order_by(CommunityPost.is_announcement.desc(), CommunityPost.created_at.desc(), CommunityPost.id.desc())
        .offset(offset).limit(limit).all()
    )
    result = []
    for post in posts:
        result.append({
            "id": post.id, "community_code": post.community_code, "author_user_id": post.author_user_id,
            "author": post.author_user, "body": post.body, "is_announcement": post.is_announcement,
            "created_at": post.created_at, "converted_report_id": post.converted_report_id,
            "comment_count": db.query(CommunityPostComment).filter(
                CommunityPostComment.post_id == post.id, CommunityPostComment.is_hidden.is_(False)
            ).count(),
        })
    return result


@router.post("/{community_code}/posts", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
def create_community_post(
    community_code: str,
    payload: PostCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    community = _community_or_404(db, community_code)
    if payload.is_announcement and actor.role not in ANNOUNCEMENT_ROLES:
        raise HTTPException(status_code=403, detail="Only authorised government staff can publish community announcements")
    post = CommunityPost(
        community_code=community.code, author_user_id=actor.id,
        body=payload.body.strip(), is_announcement=payload.is_announcement,
    )
    if not post.body:
        raise HTTPException(status_code=422, detail="Post text cannot be empty")
    _enforce_community_rate_limit(db, CommunityPost, actor.id, MAX_POSTS_PER_WINDOW, "community post", post.body)
    db.add(post)
    db.flush()
    record_audit_event(
        db, actor_user_id=actor.id, action="community.post_created", entity_type="community_post",
        entity_id=post.id, summary="A community discussion post was created",
        details={"community_code": community.code, "announcement": post.is_announcement},
    )
    db.commit()
    db.refresh(post)
    community_live_connections.broadcast_sync(community.code, {"type": "post_created", "post_id": post.id})
    return {"id": post.id, "community_code": post.community_code, "author_user_id": actor.id,
            "author": actor, "body": post.body, "is_announcement": post.is_announcement,
            "created_at": post.created_at, "comment_count": 0, "converted_report_id": post.converted_report_id}


@router.get("/posts/{post_id}")
def get_public_community_post(
    post_id: int, db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    """Read an individual public post without authentication or community membership."""
    post = _post_or_404(db, post_id)
    community = _community_or_404(db, post.community_code)
    ward = db.query(Ward).filter(Ward.code == community.ward_code, Ward.is_active.is_(True)).first()
    if ward is None:
        raise HTTPException(status_code=404, detail="Community location not found")
    lga = db.query(LocalGovernmentArea).filter(
        LocalGovernmentArea.code == ward.lga_code,
        LocalGovernmentArea.state_code.is_not(None),
    ).first()
    if lga is None:
        raise HTTPException(status_code=404, detail="Community location not found")
    state = db.query(State).filter(State.code == lga.state_code).first()
    if state is None:
        raise HTTPException(status_code=404, detail="Community location not found")
    return {
        "id": post.id,
        "community_code": post.community_code,
        "author_user_id": post.author_user_id,
        "author": {"id": post.author_user.id, "full_name": post.author_user.full_name},
        "body": post.body,
        "is_announcement": post.is_announcement,
        "created_at": post.created_at,
        "comment_count": db.query(CommunityPostComment).filter(
            CommunityPostComment.post_id == post.id,
            CommunityPostComment.is_hidden.is_(False),
        ).count(),
        **_engagement_summary(db, post.id, _optional_viewer(credentials, db)),
        "state_code": state.code,
        "state_name": state.name,
        "lga_code": lga.code,
        **_post_media_summary(db, post.id),
        "lga_name": lga.name,
    }


@router.get("/posts/{post_id}/comments", response_model=list[CommentResponse])
def list_post_comments(
    post_id: int, db: Session = Depends(get_db)
):
    post = _post_or_404(db, post_id)
    comments = db.query(CommunityPostComment).filter(
        CommunityPostComment.post_id == post_id, CommunityPostComment.is_hidden.is_(False)
    ).order_by(CommunityPostComment.created_at.asc(), CommunityPostComment.id.asc()).all()
    return [{"id": item.id, "post_id": item.post_id, "author_user_id": item.author_user_id,
             "author": item.author_user, "body": item.body, "parent_comment_id": item.parent_comment_id,
             "reply_count": db.query(CommunityPostComment).filter(
                 CommunityPostComment.parent_comment_id == item.id, CommunityPostComment.is_hidden.is_(False)
             ).count(), "created_at": item.created_at} for item in comments]


@router.post("/posts/{post_id}/comments", response_model=CommentResponse, status_code=status.HTTP_201_CREATED)
def create_post_comment(
    post_id: int, payload: CommentCreate,
    db: Session = Depends(get_db), actor: User = Depends(get_current_user),
):
    post = _post_or_404(db, post_id)
    body = payload.body.strip()
    if not body:
        raise HTTPException(status_code=422, detail="Comment cannot be empty")
    _enforce_community_rate_limit(db, CommunityPostComment, actor.id, MAX_COMMENTS_PER_WINDOW, "comment", body)
    parent_id = payload.parent_comment_id
    if parent_id is not None:
        parent = db.query(CommunityPostComment).filter(
            CommunityPostComment.id == parent_id, CommunityPostComment.post_id == post.id,
            CommunityPostComment.is_hidden.is_(False), CommunityPostComment.parent_comment_id.is_(None),
        ).first()
        if parent is None:
            raise HTTPException(status_code=404, detail="Parent comment not found")
    comment = CommunityPostComment(post_id=post.id, author_user_id=actor.id, body=body, parent_comment_id=parent_id)
    db.add(comment)
    db.flush()
    record_audit_event(
        db, actor_user_id=actor.id, action="community.comment_created", entity_type="community_post",
        entity_id=post.id, summary="A community discussion comment was created",
        details={"comment_id": comment.id, "community_code": post.community_code},
    )
    db.commit()
    db.refresh(comment)
    community_live_connections.broadcast_sync(post.community_code, {"type": "comment_created", "post_id": post.id, "comment_id": comment.id})
    return {"id": comment.id, "post_id": post.id, "author_user_id": actor.id,
            "author": actor, "body": comment.body, "parent_comment_id": comment.parent_comment_id,
            "reply_count": 0, "created_at": comment.created_at}


@router.post("/posts/{post_id}/like")
def like_public_community_post(post_id: int, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    post = _post_or_404(db, post_id)
    if db.query(CommunityPostLike).filter(CommunityPostLike.post_id == post.id, CommunityPostLike.user_id == actor.id).first() is None:
        db.add(CommunityPostLike(post_id=post.id, user_id=actor.id))
        try: db.commit()
        except Exception:
            db.rollback()
            if db.query(CommunityPostLike).filter(CommunityPostLike.post_id == post.id, CommunityPostLike.user_id == actor.id).first() is None: raise
    return {"post_id": post.id, "viewer_has_liked": True, "like_count": db.query(CommunityPostLike).filter(CommunityPostLike.post_id == post.id).count()}

@router.delete("/posts/{post_id}/like")
def unlike_public_community_post(post_id: int, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    post = _post_or_404(db, post_id)
    db.query(CommunityPostLike).filter(CommunityPostLike.post_id == post.id, CommunityPostLike.user_id == actor.id).delete(synchronize_session=False)
    db.commit()
    return {"post_id": post.id, "viewer_has_liked": False, "like_count": db.query(CommunityPostLike).filter(CommunityPostLike.post_id == post.id).count()}

@router.post("/posts/{post_id}/share")
def record_public_community_post_share(post_id: int, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    post = _post_or_404(db, post_id)
    if db.query(CommunityPostShare).filter(CommunityPostShare.post_id == post.id, CommunityPostShare.user_id == actor.id).first() is None:
        db.add(CommunityPostShare(post_id=post.id, user_id=actor.id))
        try: db.commit()
        except Exception:
            db.rollback()
            if db.query(CommunityPostShare).filter(CommunityPostShare.post_id == post.id, CommunityPostShare.user_id == actor.id).first() is None: raise
    return {"post_id": post.id, "share_count": db.query(CommunityPostShare).filter(CommunityPostShare.post_id == post.id).count(), "recorded": True}

@router.patch("/posts/{post_id}/moderation", status_code=status.HTTP_200_OK)
def moderate_community_post(
    post_id: int, payload: ModerationUpdate,
    db: Session = Depends(get_db), actor: User = Depends(get_current_user),
):
    if actor.role not in MODERATOR_ROLES:
        raise HTTPException(status_code=403, detail="Community moderation permission required")
    post = db.query(CommunityPost).filter(CommunityPost.id == post_id).first()
    if post is None:
        raise HTTPException(status_code=404, detail="Community post not found")
    post.is_hidden = payload.is_hidden
    post.moderated_by_user_id = actor.id
    post.moderated_at = datetime.now(timezone.utc)
    record_audit_event(
        db, actor_user_id=actor.id, action="community.post_moderated", entity_type="community_post",
        entity_id=post.id, summary="A community post was moderated",
        details={"hidden": payload.is_hidden, "community_code": post.community_code},
    )
    db.commit()
    community_live_connections.broadcast_sync(post.community_code, {"type": "post_moderated", "post_id": post.id})
    return {"id": post.id, "is_hidden": post.is_hidden, "moderated_at": post.moderated_at}


class ImageResponse(BaseModel):
    id: int
    post_id: int
    uploaded_by_user_id: int
    original_filename: str
    content_type: str
    size_bytes: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


def _community_image_path(storage_key: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", storage_key):
        raise HTTPException(status_code=404, detail="Community image not found")
    root = Path(os.getenv("COMMUNITY_MEDIA_DIR", "./private_uploads/community-media")).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    target = (root / storage_key).resolve()
    if target.parent != root:
        raise HTTPException(status_code=404, detail="Community image not found")
    return target


def _image_content_type(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    return None


@router.post("/posts/{post_id}/images", response_model=ImageResponse, status_code=status.HTTP_201_CREATED)
def upload_community_image(
    post_id: int, file: UploadFile = File(...),
    db: Session = Depends(get_db), actor: User = Depends(get_current_user),
):
    post = _post_or_404(db, post_id)
    _require_post_author(post, actor.id)
    media_count = (
        db.query(CommunityPostImage).filter(CommunityPostImage.post_id == post.id).count()
        + db.query(CommunityPostAttachment).filter(CommunityPostAttachment.post_id == post.id).count()
    )
    if media_count >= MAX_POST_MEDIA:
        raise HTTPException(status_code=422, detail=f"A post can contain at most {MAX_POST_MEDIA} photos or videos")
    if is_production_environment() and not storage_is_production_ready():
        raise HTTPException(status_code=503, detail="Community image uploads require private durable storage and malware scanning.")
    data = file.file.read(MAX_IMAGE_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail="The selected image is empty")
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image exceeds the configured upload limit")
    detected = _image_content_type(data)
    declared = (file.content_type or "").lower().strip()
    suffix = Path(file.filename or "").suffix.lower()
    expected_suffix = {"image/jpeg": {".jpg", ".jpeg"}, "image/png": {".png"}}
    if detected is None or detected != declared or suffix not in expected_suffix[detected]:
        raise HTTPException(status_code=415, detail="Upload a valid JPEG or PNG image with a matching file type and extension")
    storage_key = uuid.uuid4().hex
    digest = hashlib.sha256(data).hexdigest()
    backend = "s3" if s3_is_configured() else "local"
    destination = _community_image_path(storage_key) if backend == "local" else None
    stored = False
    try:
        try:
            scan_bytes(data)
            if backend == "s3":
                store_object(storage_key, data, detected, digest)
            else:
                destination.write_bytes(data)
            stored = True
        except StorageNotConfigured as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from exc
        image = CommunityPostImage(
            post_id=post.id, uploaded_by_user_id=actor.id,
            original_filename=re.sub(r"[^A-Za-z0-9._ -]", "_", Path(file.filename or "image").name)[:255],
            storage_key=storage_key, storage_backend=backend, content_type=detected,
            size_bytes=len(data), sha256=digest,
        )
        db.add(image)
        db.flush()
        record_audit_event(
            db, actor_user_id=actor.id, action="community.image_uploaded", entity_type="community_post",
            entity_id=post.id, summary="A private image was attached to a community post",
            details={"image_id": image.id, "content_type": detected, "size_bytes": len(data), "storage_backend": backend},
        )
        db.commit()
        db.refresh(image)
        community_live_connections.broadcast_sync(post.community_code, {"type": "evidence_uploaded", "post_id": post.id})
        return image
    except Exception:
        db.rollback()
        if stored and backend == "s3":
            delete_object(storage_key)
        elif destination is not None:
            destination.unlink(missing_ok=True)
        raise
    finally:
        file.file.close()


@router.get("/posts/{post_id}/images", response_model=list[ImageResponse])
def list_community_images(
    post_id: int, db: Session = Depends(get_db),
):
    post = _post_or_404(db, post_id)
    return db.query(CommunityPostImage).filter(
        CommunityPostImage.post_id == post_id
    ).order_by(CommunityPostImage.created_at.asc()).all()


@router.get("/posts/{post_id}/images/{image_id}")
def download_community_image(
    post_id: int, image_id: int,
    db: Session = Depends(get_db),
):
    post = _post_or_404(db, post_id)
    image = db.query(CommunityPostImage).filter(
        CommunityPostImage.id == image_id, CommunityPostImage.post_id == post_id
    ).first()
    if image is None:
        raise HTTPException(status_code=404, detail="Community image not found")
    headers = {
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "public, max-age=300",
        "Content-Disposition": f'inline; filename="{image.original_filename}"',
    }
    if image.storage_backend == "s3":
        try:
            obj = read_object(image.storage_key)
        except (StorageNotConfigured, FileNotFoundError) as exc:
            raise HTTPException(status_code=404, detail="Community image is unavailable") from exc
        return StreamingResponse(obj["Body"].iter_chunks(chunk_size=64 * 1024), media_type=image.content_type, headers=headers)
    path = _community_image_path(image.storage_key)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Community image is unavailable")
    return FileResponse(path, media_type=image.content_type, filename=image.original_filename, headers=headers)


class CommunityReportConversion(BaseModel):
    title: str | None = Field(default=None, max_length=180)
    category: str = Field(min_length=2, max_length=100)
    address: str = Field(min_length=3, max_length=300)


@router.post("/posts/{post_id}/convert-to-report", status_code=status.HTTP_201_CREATED)
def convert_community_post_to_report(
    post_id: int, payload: CommunityReportConversion,
    db: Session = Depends(get_db), actor: User = Depends(get_current_user),
):
    post = db.query(CommunityPost).filter(
        CommunityPost.id == post_id, CommunityPost.is_hidden.is_(False)
    ).with_for_update().first()
    if post is None:
        raise HTTPException(status_code=404, detail="Community post not found")
    if post.author_user_id != actor.id:
        raise HTTPException(status_code=403, detail="Only the person who created this post can convert it into a report")
    _require_membership(db, post.community_code, actor.id)
    if post.converted_report_id is not None:
        raise HTTPException(status_code=409, detail="This community post has already been converted into a report")
    community = _community_or_404(db, post.community_code)
    ward = db.get(Ward, community.ward_code)
    lga = db.get(LocalGovernmentArea, ward.lga_code) if ward else None
    state = db.get(State, lga.state_code) if lga else None
    if ward is None or lga is None or state is None:
        raise HTTPException(status_code=409, detail="The community location directory is incomplete; an administrator must verify it before reporting")
    report_payload = ReportCreate(
        title=(payload.title or post.body.splitlines()[0][:180]).strip() or "Community-reported issue",
        description=f"{post.body.strip()}\n\nSubmitted from Community Connect post #{post.id}.",
        category=payload.category.strip(),
        latitude=None, longitude=None, address=payload.address.strip(),
        incident_state_code=state.code, incident_lga_code=lga.code,
        incident_ward_code=ward.code, incident_community_code=community.code,
    )
    from app.routers.reports import create_report
    report = create_report(report_payload, BackgroundTasks(), db, actor)

    # Carry community evidence into the official report's private evidence list.
    source_evidence = (
        db.query(CommunityPostImage).filter(CommunityPostImage.post_id == post.id).all()
        + db.query(CommunityPostAttachment).filter(CommunityPostAttachment.post_id == post.id).all()
    )
    report_evidence_count = 0
    report_media_root = Path(os.getenv("REPORT_ATTACHMENT_DIR", "./private_uploads/report-evidence")).expanduser().resolve()
    report_media_root.mkdir(parents=True, exist_ok=True)
    for item in source_evidence:
        if item.storage_backend == "local":
            source_path = _community_image_path(item.storage_key)
            if not source_path.is_file():
                continue
            destination = (report_media_root / item.storage_key).resolve()
            if destination.parent != report_media_root:
                continue
            destination.write_bytes(source_path.read_bytes())
        db.add(ReportAttachment(
            report_id=report.id, uploaded_by_user_id=item.uploaded_by_user_id,
            original_filename=item.original_filename, storage_key=item.storage_key,
            storage_backend=item.storage_backend, content_type=item.content_type,
            size_bytes=item.size_bytes, sha256=item.sha256,
        ))
        report_evidence_count += 1

    post.converted_report_id = report.id
    record_audit_event(
        db, actor_user_id=actor.id, action="community.post_converted_to_report",
        entity_type="community_post", entity_id=post.id,
        summary="A community discussion was submitted as an official report",
        details={"report_id": report.id, "community_code": community.code,
                 "evidence_count": report_evidence_count},
    )
    db.commit()
    community_live_connections.broadcast_sync(community.code, {"type": "post_converted_to_report", "post_id": post.id, "report_id": report.id})
    return {"report_id": report.id, "title": report.title, "status": report.status,
            "location": payload.address.strip(), "community_code": community.code}


class CommunityAttachmentResponse(BaseModel):
    id: int
    post_id: int
    uploaded_by_user_id: int
    original_filename: str
    content_type: str
    size_bytes: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


def _video_content_type(data: bytes) -> str | None:
    if len(data) >= 12 and data[4:8] == b"ftyp":
        return "video/quicktime" if data[8:12] == b"qt  " else "video/mp4"
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm"
    return None


@router.post("/posts/{post_id}/attachments", response_model=CommunityAttachmentResponse, status_code=status.HTTP_201_CREATED)
def upload_community_video(
    post_id: int, file: UploadFile = File(...),
    db: Session = Depends(get_db), actor: User = Depends(get_current_user),
):
    post = _post_or_404(db, post_id)
    _require_post_author(post, actor.id)
    media_count = (
        db.query(CommunityPostImage).filter(CommunityPostImage.post_id == post.id).count()
        + db.query(CommunityPostAttachment).filter(CommunityPostAttachment.post_id == post.id).count()
    )
    if media_count >= MAX_POST_MEDIA:
        raise HTTPException(status_code=422, detail=f"A post can contain at most {MAX_POST_MEDIA} photos or videos")
    if is_production_environment() and not storage_is_production_ready():
        raise HTTPException(status_code=503, detail="Community video uploads require private durable storage and malware scanning.")
    data = file.file.read(MAX_VIDEO_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail="The selected video is empty")
    if len(data) > MAX_VIDEO_BYTES:
        raise HTTPException(status_code=413, detail="Video exceeds the configured upload limit")
    detected = _video_content_type(data)
    declared = (file.content_type or "").lower().strip()
    suffixes = {"video/mp4": {".mp4", ".m4v"}, "video/quicktime": {".mov"}, "video/webm": {".webm"}}
    if detected is None or detected != declared or Path(file.filename or "").suffix.lower() not in suffixes[detected]:
        raise HTTPException(status_code=415, detail="Upload a valid MP4, WebM, or QuickTime video with a matching file type and extension")
    storage_key = uuid.uuid4().hex
    digest = hashlib.sha256(data).hexdigest()
    backend = "s3" if s3_is_configured() else "local"
    destination = _community_image_path(storage_key) if backend == "local" else None
    stored = False
    try:
        try:
            scan_bytes(data)
            if backend == "s3":
                store_object(storage_key, data, detected, digest)
            else:
                destination.write_bytes(data)
            stored = True
        except StorageNotConfigured as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from exc
        attachment = CommunityPostAttachment(
            post_id=post.id, uploaded_by_user_id=actor.id,
            original_filename=re.sub(r"[^A-Za-z0-9._ -]", "_", Path(file.filename or "video").name)[:255],
            storage_key=storage_key, storage_backend=backend, content_type=detected,
            size_bytes=len(data), sha256=digest,
        )
        db.add(attachment)
        db.flush()
        record_audit_event(
            db, actor_user_id=actor.id, action="community.video_uploaded",
            entity_type="community_post", entity_id=post.id,
            summary="A private video was attached to a community post",
            details={"attachment_id": attachment.id, "content_type": detected, "size_bytes": len(data)},
        )
        db.commit()
        db.refresh(attachment)
        community_live_connections.broadcast_sync(post.community_code, {"type": "evidence_uploaded", "post_id": post.id})
        return attachment
    except Exception:
        db.rollback()
        if stored and backend == "s3":
            delete_object(storage_key)
        elif destination is not None:
            destination.unlink(missing_ok=True)
        raise
    finally:
        file.file.close()


@router.get("/posts/{post_id}/attachments", response_model=list[CommunityAttachmentResponse])
def list_community_attachments(
    post_id: int, db: Session = Depends(get_db),
):
    post = _post_or_404(db, post_id)
    return db.query(CommunityPostAttachment).filter(
        CommunityPostAttachment.post_id == post_id
    ).order_by(CommunityPostAttachment.created_at.asc()).all()


@router.get("/posts/{post_id}/attachments/{attachment_id}")
def download_community_attachment(
    post_id: int, attachment_id: int,
    db: Session = Depends(get_db),
):
    post = _post_or_404(db, post_id)
    attachment = db.query(CommunityPostAttachment).filter(
        CommunityPostAttachment.id == attachment_id, CommunityPostAttachment.post_id == post_id
    ).first()
    if attachment is None:
        raise HTTPException(status_code=404, detail="Community attachment not found")
    headers = {
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "public, max-age=300",
        "Content-Disposition": f'inline; filename="{attachment.original_filename}"',
    }
    if attachment.storage_backend == "s3":
        try:
            obj = read_object(attachment.storage_key)
        except (StorageNotConfigured, FileNotFoundError) as exc:
            raise HTTPException(status_code=404, detail="Community attachment is unavailable") from exc
        return StreamingResponse(obj["Body"].iter_chunks(chunk_size=64 * 1024), media_type=attachment.content_type, headers=headers)
    path = _community_image_path(attachment.storage_key)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Community attachment is unavailable")
    return FileResponse(path, media_type=attachment.content_type, filename=attachment.original_filename, headers=headers)


class ChatMessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class ChatMessageResponse(BaseModel):
    id: int
    community_code: str
    author_user_id: int
    author: AuthorSummary
    body: str
    created_at: datetime
    image_id: int | None = None
    image_content_type: str | None = None
    image_original_filename: str | None = None

    model_config = ConfigDict(from_attributes=True)


@router.get("/{community_code}/chat/messages", response_model=list[ChatMessageResponse])
def list_community_chat_messages(
    community_code: str,
    limit: int = Query(default=50, ge=1, le=100),
    before_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    community = _community_or_404(db, community_code)
    _require_membership(db, community.code, actor.id)
    query = db.query(CommunityChatMessage).filter(
        CommunityChatMessage.community_code == community.code,
        CommunityChatMessage.is_deleted == 0,
    )
    if before_id is not None:
        query = query.filter(CommunityChatMessage.id < before_id)
    messages = query.order_by(CommunityChatMessage.id.desc()).limit(limit).all()
    return [
        {"id": item.id, "community_code": item.community_code,
         "author_user_id": item.author_user_id, "author": item.author_user,
         "body": item.body, "created_at": item.created_at,
         "image_id": item.id if item.image_storage_key else None,
         "image_content_type": item.image_content_type,
         "image_original_filename": item.image_original_filename}
        for item in reversed(messages)
    ]


@router.post("/{community_code}/chat/messages", response_model=ChatMessageResponse, status_code=status.HTTP_201_CREATED)
def create_community_chat_message(
    community_code: str,
    payload: ChatMessageCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    community = _community_or_404(db, community_code)
    _require_membership(db, community.code, actor.id)
    body = payload.body.strip()
    if not body:
        raise HTTPException(status_code=422, detail="Chat message cannot be empty")
    message = CommunityChatMessage(
        community_code=community.code,
        author_user_id=actor.id,
        body=body,
    )
    db.add(message)
    db.flush()
    record_audit_event(
        db, actor_user_id=actor.id, action="community.chat_message_created",
        entity_type="community_chat_message", entity_id=message.id,
        summary="A message was sent to a community chat",
        details={"community_code": community.code},
    )
    db.commit()
    db.refresh(message)
    community_live_connections.broadcast_sync(
        community.code,
        {"type": "chat_message_created", "message_id": message.id},
    )
    return {
        "id": message.id, "community_code": message.community_code,
        "author_user_id": message.author_user_id, "author": actor,
        "body": message.body, "created_at": message.created_at,
        "image_id": message.id if message.image_storage_key else None,
        "image_content_type": message.image_content_type,
        "image_original_filename": message.image_original_filename,
    }


@router.post("/{community_code}/chat/messages/image", response_model=ChatMessageResponse, status_code=status.HTTP_201_CREATED)
def create_community_chat_image_message(
    community_code: str, file: UploadFile = File(...), body: str = Form(default=""),
    db: Session = Depends(get_db), actor: User = Depends(get_current_user),
):
    community = _community_or_404(db, community_code)
    _require_membership(db, community.code, actor.id)
    if is_production_environment() and not storage_is_production_ready():
        raise HTTPException(status_code=503, detail="Community photo sharing requires private durable storage and malware scanning.")
    caption = body.strip()
    if len(caption) > 2000:
        raise HTTPException(status_code=422, detail="Photo caption cannot exceed 2,000 characters")
    data = file.file.read(MAX_IMAGE_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail="The selected photo is empty")
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Photo exceeds the configured upload limit")
    detected = _image_content_type(data)
    declared = (file.content_type or "").lower().strip()
    suffix = Path(file.filename or "").suffix.lower()
    expected_suffix = {"image/jpeg": {".jpg", ".jpeg"}, "image/png": {".png"}}
    if detected is None or detected != declared or suffix not in expected_suffix[detected]:
        raise HTTPException(status_code=415, detail="Upload a valid JPEG or PNG photo with a matching file type and extension")
    storage_key = uuid.uuid4().hex
    digest = hashlib.sha256(data).hexdigest()
    backend = "s3" if s3_is_configured() else "local"
    destination = _community_image_path(storage_key) if backend == "local" else None
    stored = False
    try:
        try:
            scan_bytes(data)
            if backend == "s3":
                store_object(storage_key, data, detected, digest)
            else:
                destination.write_bytes(data)
            stored = True
        except StorageNotConfigured as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from exc
        message = CommunityChatMessage(
            community_code=community.code, author_user_id=actor.id, body=caption,
            image_storage_key=storage_key, image_storage_backend=backend,
            image_content_type=detected,
            image_original_filename=re.sub(r"[^A-Za-z0-9._ -]", "_", Path(file.filename or "photo").name)[:255],
            image_size_bytes=len(data), image_sha256=digest,
        )
        db.add(message)
        db.flush()
        record_audit_event(db, actor_user_id=actor.id, action="community.chat_photo_uploaded",
            entity_type="community_chat_message", entity_id=message.id,
            summary="A private photo was shared in a community chat",
            details={"community_code": community.code, "content_type": detected, "size_bytes": len(data)})
        db.commit()
        db.refresh(message)
        community_live_connections.broadcast_sync(community.code, {"type": "chat_message_created", "message_id": message.id})
        return {"id": message.id, "community_code": message.community_code,
            "author_user_id": message.author_user_id, "author": actor, "body": message.body,
            "created_at": message.created_at, "image_id": message.id,
            "image_content_type": message.image_content_type,
            "image_original_filename": message.image_original_filename}
    except Exception:
        db.rollback()
        if stored and backend == "s3":
            delete_object(storage_key)
        elif destination is not None:
            destination.unlink(missing_ok=True)
        raise
    finally:
        file.file.close()


@router.get("/{community_code}/chat/messages/{message_id}/image")
def download_community_chat_image(
    community_code: str, message_id: int,
    db: Session = Depends(get_db), actor: User = Depends(get_current_user),
):
    community = _community_or_404(db, community_code)
    _require_membership(db, community.code, actor.id)
    message = db.query(CommunityChatMessage).filter(
        CommunityChatMessage.id == message_id,
        CommunityChatMessage.community_code == community.code,
        CommunityChatMessage.is_deleted == 0,
    ).first()
    if message is None or not message.image_storage_key:
        raise HTTPException(status_code=404, detail="Community chat photo not found")
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"}
    if message.image_storage_backend == "s3":
        try:
            obj = read_object(message.image_storage_key)
        except (StorageNotConfigured, FileNotFoundError) as exc:
            raise HTTPException(status_code=404, detail="Community chat photo is unavailable") from exc
        return StreamingResponse(obj["Body"].iter_chunks(chunk_size=64 * 1024), media_type=message.image_content_type, headers=headers)
    path = _community_image_path(message.image_storage_key)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Community chat photo is unavailable")
    return FileResponse(path, media_type=message.image_content_type, filename=message.image_original_filename, headers=headers)


# LGA-wide rooms are separate from ward/community rooms. Membership is scoped to
# the selected LGA and does not grant access to any other geographic room.
def _lga_or_404(db: Session, lga_code: str) -> LocalGovernmentArea:
    lga = db.query(LocalGovernmentArea).filter(LocalGovernmentArea.code == lga_code).first()
    if lga is None:
        raise HTTPException(status_code=404, detail="Local Government Area not found")
    return lga


def _require_lga_chat_membership(db: Session, lga_code: str, user_id: int):
    membership = db.query(LocalGovernmentChatMembership).filter(
        LocalGovernmentChatMembership.lga_code == lga_code,
        LocalGovernmentChatMembership.user_id == user_id,
        LocalGovernmentChatMembership.is_active == 1,
    ).first()
    if membership is None:
        raise HTTPException(status_code=403, detail="Join this LGA chat before reading or sharing messages")
    return membership


def _lga_room_code(lga_code: str) -> str:
    return f"LGA-{lga_code}"


@router.get("/lgas/{lga_code}/chat/membership")
def get_lga_chat_membership(lga_code: str, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    lga = _lga_or_404(db, lga_code)
    membership = db.query(LocalGovernmentChatMembership).filter(
        LocalGovernmentChatMembership.lga_code == lga.code,
        LocalGovernmentChatMembership.user_id == actor.id,
        LocalGovernmentChatMembership.is_active == 1,
    ).first()
    return {"room_code": _lga_room_code(lga.code), "lga_code": lga.code, "lga_name": lga.name,
            "is_member": membership is not None, "joined_at": membership.joined_at if membership else None}


@router.post("/lgas/{lga_code}/chat/membership")
def join_lga_chat(lga_code: str, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    lga = _lga_or_404(db, lga_code)
    membership = db.query(LocalGovernmentChatMembership).filter(
        LocalGovernmentChatMembership.lga_code == lga.code,
        LocalGovernmentChatMembership.user_id == actor.id,
    ).first()
    if membership is None:
        membership = LocalGovernmentChatMembership(lga_code=lga.code, user_id=actor.id, is_active=1)
        db.add(membership)
    else:
        membership.is_active = 1
        membership.joined_at = datetime.now(timezone.utc)
    record_audit_event(db, actor_user_id=actor.id, action="community.lga_chat_joined",
        entity_type="local_government_area", entity_id=None, summary="A citizen joined an LGA-wide chat",
        details={"lga_code": lga.code})
    db.commit()
    return {"room_code": _lga_room_code(lga.code), "lga_code": lga.code, "lga_name": lga.name,
            "is_member": True, "joined_at": membership.joined_at}


@router.delete("/lgas/{lga_code}/chat/membership")
def leave_lga_chat(lga_code: str, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    lga = _lga_or_404(db, lga_code)
    membership = db.query(LocalGovernmentChatMembership).filter(
        LocalGovernmentChatMembership.lga_code == lga.code,
        LocalGovernmentChatMembership.user_id == actor.id,
    ).first()
    if membership is not None:
        membership.is_active = 0
        record_audit_event(db, actor_user_id=actor.id, action="community.lga_chat_left",
            entity_type="local_government_area", entity_id=None, summary="A citizen left an LGA-wide chat",
            details={"lga_code": lga.code})
        db.commit()
    return {"room_code": _lga_room_code(lga.code), "is_member": False}


@router.get("/lgas/{lga_code}/chat/messages", response_model=list[ChatMessageResponse])
def list_lga_chat_messages(lga_code: str, limit: int = Query(default=50, ge=1, le=100),
    before_id: int | None = Query(default=None, ge=1), db: Session = Depends(get_db),
    actor: User = Depends(get_current_user)):
    lga = _lga_or_404(db, lga_code)
    _require_lga_chat_membership(db, lga.code, actor.id)
    query = db.query(LocalGovernmentChatMessage).filter(
        LocalGovernmentChatMessage.lga_code == lga.code, LocalGovernmentChatMessage.is_deleted == 0)
    if before_id is not None:
        query = query.filter(LocalGovernmentChatMessage.id < before_id)
    messages = query.order_by(LocalGovernmentChatMessage.id.desc()).limit(limit).all()
    return [{"id": item.id, "community_code": _lga_room_code(lga.code),
        "author_user_id": item.author_user_id, "author": item.author_user, "body": item.body,
        "created_at": item.created_at, "image_id": item.id if item.image_storage_key else None,
        "image_content_type": item.image_content_type, "image_original_filename": item.image_original_filename}
        for item in reversed(messages)]


@router.post("/lgas/{lga_code}/chat/messages", response_model=ChatMessageResponse, status_code=status.HTTP_201_CREATED)
def create_lga_chat_message(lga_code: str, payload: ChatMessageCreate,
    db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    lga = _lga_or_404(db, lga_code)
    _require_lga_chat_membership(db, lga.code, actor.id)
    body = payload.body.strip()
    if not body:
        raise HTTPException(status_code=422, detail="Chat message cannot be empty")
    message = LocalGovernmentChatMessage(lga_code=lga.code, author_user_id=actor.id, body=body)
    db.add(message)
    db.flush()
    record_audit_event(db, actor_user_id=actor.id, action="community.lga_chat_message_created",
        entity_type="lga_chat_message", entity_id=message.id, summary="A message was sent to an LGA-wide chat",
        details={"lga_code": lga.code})
    db.commit()
    db.refresh(message)
    community_live_connections.broadcast_sync(_lga_room_code(lga.code),
        {"type": "chat_message_created", "message_id": message.id})
    return {"id": message.id, "community_code": _lga_room_code(lga.code),
        "author_user_id": actor.id, "author": actor, "body": message.body, "created_at": message.created_at}


@router.post("/lgas/{lga_code}/chat/messages/image", response_model=ChatMessageResponse, status_code=status.HTTP_201_CREATED)
def create_lga_chat_image_message(lga_code: str, file: UploadFile = File(...), body: str = Form(default=""),
    db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    lga = _lga_or_404(db, lga_code)
    _require_lga_chat_membership(db, lga.code, actor.id)
    if is_production_environment() and not storage_is_production_ready():
        raise HTTPException(status_code=503, detail="LGA chat photo sharing requires private durable storage and malware scanning.")
    caption = body.strip()
    if len(caption) > 2000:
        raise HTTPException(status_code=422, detail="Photo caption cannot exceed 2,000 characters")
    data = file.file.read(MAX_IMAGE_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail="The selected photo is empty")
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Photo exceeds the configured upload limit")
    detected = _image_content_type(data)
    declared = (file.content_type or "").lower().strip()
    suffix = Path(file.filename or "").suffix.lower()
    expected_suffix = {"image/jpeg": {".jpg", ".jpeg"}, "image/png": {".png"}}
    if detected is None or detected != declared or suffix not in expected_suffix[detected]:
        raise HTTPException(status_code=415, detail="Upload a valid JPEG or PNG photo with a matching file type and extension")
    storage_key = uuid.uuid4().hex
    digest = hashlib.sha256(data).hexdigest()
    backend = "s3" if s3_is_configured() else "local"
    destination = _community_image_path(storage_key) if backend == "local" else None
    stored = False
    try:
        scan_bytes(data)
        if backend == "s3": store_object(storage_key, data, detected, digest)
        else: destination.write_bytes(data)
        stored = True
        message = LocalGovernmentChatMessage(lga_code=lga.code, author_user_id=actor.id, body=caption,
            image_storage_key=storage_key, image_storage_backend=backend, image_content_type=detected,
            image_original_filename=re.sub(r"[^A-Za-z0-9._ -]", "_", Path(file.filename or "photo").name)[:255],
            image_size_bytes=len(data), image_sha256=digest)
        db.add(message)
        db.flush()
        record_audit_event(db, actor_user_id=actor.id, action="community.lga_chat_photo_uploaded",
            entity_type="lga_chat_message", entity_id=message.id, summary="A private photo was shared in an LGA-wide chat",
            details={"lga_code": lga.code, "content_type": detected, "size_bytes": len(data)})
        db.commit()
        db.refresh(message)
        community_live_connections.broadcast_sync(_lga_room_code(lga.code),
            {"type": "chat_message_created", "message_id": message.id})
        return {"id": message.id, "community_code": _lga_room_code(lga.code), "author_user_id": actor.id,
            "author": actor, "body": message.body, "created_at": message.created_at, "image_id": message.id,
            "image_content_type": message.image_content_type, "image_original_filename": message.image_original_filename}
    except Exception:
        db.rollback()
        if stored and backend == "s3": delete_object(storage_key)
        elif destination is not None: destination.unlink(missing_ok=True)
        raise
    finally:
        file.file.close()


@router.get("/lgas/{lga_code}/chat/messages/{message_id}/image")
def download_lga_chat_image(lga_code: str, message_id: int,
    db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    lga = _lga_or_404(db, lga_code)
    _require_lga_chat_membership(db, lga.code, actor.id)
    message = db.query(LocalGovernmentChatMessage).filter(
        LocalGovernmentChatMessage.id == message_id, LocalGovernmentChatMessage.lga_code == lga.code,
        LocalGovernmentChatMessage.is_deleted == 0).first()
    if message is None or not message.image_storage_key:
        raise HTTPException(status_code=404, detail="LGA chat photo not found")
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"}
    if message.image_storage_backend == "s3":
        try: obj = read_object(message.image_storage_key)
        except (StorageNotConfigured, FileNotFoundError) as exc:
            raise HTTPException(status_code=404, detail="LGA chat photo is unavailable") from exc
        return StreamingResponse(obj["Body"].iter_chunks(chunk_size=64 * 1024), media_type=message.image_content_type, headers=headers)
    path = _community_image_path(message.image_storage_key)
    if not path.is_file(): raise HTTPException(status_code=404, detail="LGA chat photo is unavailable")
    return FileResponse(path, media_type=message.image_content_type, filename=message.image_original_filename, headers=headers)


@router.websocket("/lgas/{lga_code}/live")
async def lga_chat_live_updates(websocket: WebSocket, lga_code: str, db: Session = Depends(get_db)):
    await websocket.accept()
    try:
        auth_message = await asyncio.wait_for(websocket.receive_json(), timeout=10)
        token = auth_message.get("token") if isinstance(auth_message, dict) and auth_message.get("type") == "authenticate" else None
        if not isinstance(token, str) or not token:
            await websocket.close(code=4401); return
        payload = decode_access_token(token)
        if payload.get("type") != "access":
            await websocket.close(code=4401); return
        user_id = int(payload.get("sub", ""))
        actor = db.query(User).filter(User.id == user_id).first()
        if actor is None or not actor.is_active or payload.get("ver", 0) != actor.token_version:
            await websocket.close(code=4401); return
        lga = _lga_or_404(db, lga_code)
        _require_lga_chat_membership(db, lga.code, actor.id)
    except asyncio.TimeoutError:
        await websocket.close(code=4401); return
    except (jwt.InvalidTokenError, TypeError, ValueError):
        await websocket.close(code=4401); return
    except HTTPException as exc:
        await websocket.close(code=4403 if exc.status_code == 403 else 4404); return
    db.close()
    room_code = _lga_room_code(lga.code)
    community_live_connections.connections.setdefault(room_code, []).append((websocket, asyncio.get_running_loop()))
    try:
        await websocket.send_json({"type": "connected", "room_code": room_code})
        while True:
            message = await websocket.receive_text()
            if message == "ping": await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        community_live_connections.disconnect(room_code, websocket)
