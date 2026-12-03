import os
from pathlib import Path

from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.config import resolve_allowed_hosts, resolve_cors_origins

from app.database import Base, engine, migrate_existing_schema, SessionLocal
from app.models import Community, Department, LocalGovernmentArea, Report, ReportAssignment, ReportAttachment, ReportComment, ReportStatusHistory, State, User, Ward
from app.models.community_content_report import CommunityContentReport  # noqa: F401 - register community moderation reports
from app.models.community_discussion import CommunityMembership, CommunityPost, CommunityPostAttachment, CommunityPostComment, CommunityPostImage  # noqa: F401 - register Community Connect tables before create_all
from app.models.community_chat import CommunityChatMessage  # noqa: F401 - register community chat messages
from app.models.audit_event import AuditEvent  # noqa: F401 - register audit table before create_all
from app.models.citizen_services import CommunityListing, PublicServiceDirectoryEntry, ReportEscalation, ReportFeedback  # noqa: F401
from app.models.notification import Notification  # noqa: F401
from app.models.password_reset_token import PasswordResetToken  # noqa: F401
from app.models.auth_security_event import AuthSecurityEvent  # noqa: F401
from app.models.login_attempt import LoginAttempt  # noqa: F401 - register persistent login throttle table
from app.models.notification_delivery import NotificationDelivery  # noqa: F401
from app.models.phone_verification import PhoneVerification  # noqa: F401
from app.models.user_preference import UserPreference  # noqa: F401
from app.models.notification_worker_heartbeat import NotificationWorkerHeartbeat  # noqa: F401 - register worker health table
from app.routers.admin import router as admin_router
from app.routers.attachments import router as attachments_router
from app.routers.auth import router as auth_router
from app.routers.departments import router as departments_router
from app.routers.citizen_services import router as citizen_services_router
from app.routers.community_spaces import router as community_spaces_router
from app.routers.community_moderation import router as community_moderation_router
from app.routers.locations import router as locations_router, seed_location_directory
from app.routers.notifications import router as notifications_router
from app.routers.public import router as public_router
from app.routers.preferences import router as preferences_router
from app.routers.reports import router as reports_router
from app.routers.sla import router as sla_router
from app.routers.staff_invitations import router as staff_invitations_router
from app.routers.webhooks import router as webhooks_router


def seed_database_locations():
    with SessionLocal() as location_session:
        seed_location_directory(location_session)


# Keep isolated unit-test databases self-contained. Non-test environments are
# initialized exclusively by the versioned Alembic migration chain at startup.
if os.getenv("ENVIRONMENT", "development").strip().lower() == "test":
    Base.metadata.create_all(bind=engine)
    migrate_existing_schema()
    seed_database_locations()


app = FastAPI(title="GovConnect Nigeria", version="1.7.0")


@app.on_event("startup")
def apply_database_migrations():
    if os.getenv("ENVIRONMENT", "development").strip().lower() == "test":
        return

    backend_dir = Path(__file__).resolve().parents[1]
    migration_config = AlembicConfig(str(backend_dir / "alembic.ini"))
    migration_config.set_main_option("script_location", str(backend_dir / "migrations"))
    alembic_command.upgrade(migration_config, "head")
    seed_database_locations()


runtime_environment = os.getenv("ENVIRONMENT", "development").strip().lower()
cors_origins = resolve_cors_origins(runtime_environment, os.getenv("CORS_ORIGINS"))
allowed_hosts = resolve_allowed_hosts(runtime_environment, os.getenv("ALLOWED_HOSTS"))
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if os.getenv("ENVIRONMENT", "development").strip().lower() == "production":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


@app.get("/")
def root():
    return {"message": "GovConnect Nigeria API is running"}


app.include_router(auth_router)
app.include_router(locations_router)
app.include_router(admin_router)
app.include_router(departments_router)
app.include_router(citizen_services_router)
app.include_router(community_spaces_router)
app.include_router(community_moderation_router)
app.include_router(reports_router)
app.include_router(attachments_router)
app.include_router(notifications_router)
app.include_router(preferences_router)
app.include_router(sla_router)
app.include_router(staff_invitations_router)
app.include_router(webhooks_router)
app.include_router(public_router)
