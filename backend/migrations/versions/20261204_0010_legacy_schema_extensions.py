"""Version legacy schema extensions instead of applying ad-hoc startup SQL.

Revision ID: 20261204_0010
Revises: 20261203_0009
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "20261204_0010"
down_revision = "20261203_0009"
branch_labels = None
depends_on = None


def _columns(table_name):
    inspector = inspect(op.get_bind())
    if table_name not in inspector.get_table_names():
        return set()
    return {column["name"] for column in inspector.get_columns(table_name)}


def _add_column(table_name, column):
    if table_name in inspect(op.get_bind()).get_table_names() and column.name not in _columns(table_name):
        op.add_column(table_name, column)


def _ensure_index(table_name, name, columns, unique=False):
    if table_name not in inspect(op.get_bind()).get_table_names():
        return
    indexes = {item["name"] for item in inspect(op.get_bind()).get_indexes(table_name)}
    if name not in indexes:
        op.create_index(name, table_name, columns, unique=unique)


def upgrade() -> None:
    # Geography provenance and department jurisdiction scope.
    for table_name in ("wards", "communities"):
        _add_column(table_name, sa.Column("source_name", sa.String(180), nullable=True))
        _add_column(table_name, sa.Column("source_reference", sa.String(500), nullable=True))
        _add_column(table_name, sa.Column("effective_from", sa.Date(), nullable=True))
        _add_column(table_name, sa.Column("imported_at", sa.DateTime(), nullable=True))
        _add_column(
            table_name,
            sa.Column("imported_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        )

    _add_column(
        "department_geographic_scopes",
        sa.Column("ward_code", sa.String(24), sa.ForeignKey("wards.code"), nullable=True),
    )
    _ensure_index(
        "department_geographic_scopes",
        "ix_department_geographic_scopes_ward_code",
        ["ward_code"],
    )

    # Report ownership, routing, SLA and verified incident location.
    report_columns = (
        ("user_id", sa.Integer(), "users.id"),
        ("department_id", sa.Integer(), "departments.id"),
        ("assigned_to_user_id", sa.Integer(), "users.id"),
        ("sla_due_at", sa.DateTime(), None),
        ("resolved_at", sa.DateTime(), None),
        ("incident_state_code", sa.String(12), None),
        ("incident_lga_code", sa.String(16), None),
        ("incident_ward_code", sa.String(24), None),
        ("incident_community_code", sa.String(32), None),
        ("gps_latitude", sa.Float(), None),
        ("gps_longitude", sa.Float(), None),
        ("location_review_status", sa.String(24), None),
        ("location_reviewed_by_user_id", sa.Integer(), "users.id"),
        ("location_reviewed_at", sa.DateTime(), None),
        ("location_review_note", sa.Text(), None),
    )
    for name, column_type, target in report_columns:
        column = sa.Column(
            name,
            column_type,
            sa.ForeignKey(target) if target else None,
            nullable=name != "location_review_status",
            server_default="not_provided" if name == "location_review_status" else None,
        )
        _add_column("reports", column)

    for name in (
        "user_id",
        "department_id",
        "assigned_to_user_id",
        "sla_due_at",
        "incident_state_code",
        "incident_lga_code",
        "incident_ward_code",
        "incident_community_code",
    ):
        _ensure_index("reports", f"ix_reports_{name}", [name])

    _add_column(
        "community_posts",
        sa.Column("converted_report_id", sa.Integer(), sa.ForeignKey("reports.id"), nullable=True),
    )
    _ensure_index(
        "community_posts",
        "ix_community_posts_converted_report_id",
        ["converted_report_id"],
        unique=True,
    )

    _add_column(
        "report_attachments",
        sa.Column("storage_backend", sa.String(16), nullable=False, server_default="local"),
    )

    # User account geography, department, phone verification and token version.
    user_columns = (
        ("department_id", sa.Integer(), "departments.id"),
        ("home_state_code", sa.String(12), None),
        ("home_lga_code", sa.String(16), None),
        ("phone_number", sa.String(20), None),
        ("phone_verified_at", sa.DateTime(), None),
        ("token_version", sa.Integer(), None),
    )
    for name, column_type, target in user_columns:
        _add_column(
            "users",
            sa.Column(
                name,
                column_type,
                sa.ForeignKey(target) if target else None,
                nullable=name != "token_version",
                server_default="0" if name == "token_version" else None,
            ),
        )

    _ensure_index("users", "ix_users_phone_number", ["phone_number"], unique=True)
    _ensure_index("users", "ix_users_department_id", ["department_id"])
    _ensure_index("users", "ix_users_home_state_code", ["home_state_code"])
    _ensure_index("users", "ix_users_home_lga_code", ["home_lga_code"])

    _ensure_index(
        "phone_verifications",
        "ix_phone_verifications_created_at",
        ["created_at"],
    )

    preference_columns = (
        ("sms_notifications", sa.Boolean(), False, sa.false()),
        ("sms_consent_at", sa.DateTime(), True, None),
        ("sms_consent_revoked_at", sa.DateTime(), True, None),
    )
    for name, column_type, nullable, default in preference_columns:
        _add_column(
            "user_preferences",
            sa.Column(name, column_type, nullable=nullable, server_default=default),
        )


def downgrade() -> None:
    # Keep rollback non-destructive: these columns may have been populated by
    # the legacy startup migrator before this revision was introduced. A schema
    # rollback must not silently discard user/report data.
    raise RuntimeError(
        "Revision 20261204_0010 is intentionally irreversible because its "
        "columns may contain application data. Restore a verified backup or "
        "write a data-preserving forward migration instead."
    )
