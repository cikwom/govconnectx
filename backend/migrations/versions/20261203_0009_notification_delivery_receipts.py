"""Persist notification provider references, receipts and failure classifications.

Revision ID: 20261203_0009
Revises: 20261130_0008
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "20261203_0009"
down_revision = "20261130_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "notification_deliveries" not in inspector.get_table_names():
        return

    columns = {column["name"] for column in inspector.get_columns("notification_deliveries")}
    additions = (
        ("failure_type", sa.String(length=40)),
        ("provider_reference", sa.String(length=120)),
        ("provider_status", sa.String(length=40)),
        ("receipt_received_at", sa.DateTime(timezone=True)),
    )
    for name, column_type in additions:
        if name not in columns:
            op.add_column("notification_deliveries", sa.Column(name, column_type, nullable=True))

    indexes = {item["name"] for item in inspect(bind).get_indexes("notification_deliveries")}
    if "ix_notification_deliveries_provider_reference" not in indexes:
        op.create_index(
            "ix_notification_deliveries_provider_reference",
            "notification_deliveries",
            ["provider_reference"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "notification_deliveries" not in inspector.get_table_names():
        return
    indexes = {item["name"] for item in inspector.get_indexes("notification_deliveries")}
    if "ix_notification_deliveries_provider_reference" in indexes:
        op.drop_index("ix_notification_deliveries_provider_reference", table_name="notification_deliveries")
    columns = {column["name"] for column in inspect(bind).get_columns("notification_deliveries")}
    for name in ("receipt_received_at", "provider_status", "provider_reference", "failure_type"):
        if name in columns:
            op.drop_column("notification_deliveries", name)
