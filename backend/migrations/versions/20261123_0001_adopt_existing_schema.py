"""Bootstrap fresh databases and adopt complete existing schemas into Alembic.

Revision ID: 20261123_0001
Revises:
Create Date: 2026-11-23

For a fresh database, create the currently registered base tables before
validating the baseline. For an existing database, create only missing tables
and refuse to stamp an incomplete pre-existing table. Later revisions own
incremental schema changes. This preserves existing rows and makes
`alembic upgrade head` usable for both new and adopted installations.
"""

from alembic import op
from sqlalchemy import inspect

from app.database import Base

# Import all model modules so metadata includes every mapped table.
from app.models import *  # noqa: F403,F401
from app.models.audit_event import AuditEvent  # noqa: F401
from app.models.auth_security_event import AuthSecurityEvent  # noqa: F401
from app.models.citizen_services import (
    CommunityListing,
    PublicServiceDirectoryEntry,
    ReportEscalation,
    ReportFeedback,
)  # noqa: F401
from app.models.login_attempt import LoginAttempt  # noqa: F401
from app.models.notification import Notification  # noqa: F401
from app.models.notification_delivery import NotificationDelivery  # noqa: F401
from app.models.password_reset_token import PasswordResetToken  # noqa: F401
from app.models.phone_verification import PhoneVerification  # noqa: F401
from app.models.staff_invitation import StaffInvitation  # noqa: F401
from app.models.user_preference import UserPreference  # noqa: F401

revision = "20261123_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    # create_all is additive: it creates absent tables but does not rewrite
    # existing tables or remove/replace their data.
    Base.metadata.create_all(bind=bind)

    inspector = inspect(bind)
    existing_tables = set(inspector.get_table_names())
    missing_tables = sorted(set(Base.metadata.tables) - existing_tables)
    missing_columns = []

    for table_name, table in Base.metadata.tables.items():
        if table_name not in existing_tables:
            continue
        existing_columns = {column["name"] for column in inspector.get_columns(table_name)}
        absent = sorted(set(table.columns.keys()) - existing_columns)
        if absent:
            missing_columns.append(f"{table_name}: {', '.join(absent)}")

    problems = []
    if missing_tables:
        problems.append("missing tables: " + ", ".join(missing_tables))
    if missing_columns:
        problems.append("incomplete existing tables: " + "; ".join(missing_columns))

    if problems:
        raise RuntimeError(
            "GovConnectX schema cannot be adopted by the Alembic baseline ("
            + " | ".join(problems)
            + "). Review the schema and apply a reviewed migration; do not stamp "
            "or force this revision over an incomplete database."
        )


def downgrade() -> None:
    # The baseline owns no application tables. Downgrading only removes the
    # Alembic version marker; it intentionally preserves all application data.
    pass
