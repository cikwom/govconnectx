"""Add notification worker liveness and cycle health records.

Revision ID: 20261204_0011
Revises: 20261204_0010
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "20261204_0011"
down_revision = "20261204_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "notification_worker_heartbeats" not in inspector.get_table_names():
        op.create_table(
            "notification_worker_heartbeats",
            sa.Column("worker_id", sa.String(length=120), primary_key=True),
            sa.Column("worker_type", sa.String(length=40), nullable=False, server_default="notification"),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="running"),
            sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_error", sa.String(length=300), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
    indexes = {item["name"] for item in inspect(bind).get_indexes("notification_worker_heartbeats")}
    if "ix_notification_worker_heartbeats_last_seen_at" not in indexes:
        op.create_index(
            "ix_notification_worker_heartbeats_last_seen_at",
            "notification_worker_heartbeats",
            ["last_seen_at"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    if "notification_worker_heartbeats" not in inspect(bind).get_table_names():
        return
    indexes = {item["name"] for item in inspect(bind).get_indexes("notification_worker_heartbeats")}
    if "ix_notification_worker_heartbeats_last_seen_at" in indexes:
        op.drop_index("ix_notification_worker_heartbeats_last_seen_at", table_name="notification_worker_heartbeats")
    op.drop_table("notification_worker_heartbeats")
