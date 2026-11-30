"""Add private reports and moderation workflow for Community Connect."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect
revision = "20261130_0008"
down_revision = "20261129_0007"
branch_labels = None
depends_on = None

def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "community_content_reports" not in inspector.get_table_names():
        op.create_table(
            "community_content_reports",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("target_type", sa.String(length=16), nullable=False),
            sa.Column("target_id", sa.Integer(), nullable=False),
            sa.Column("reporter_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("reason", sa.String(length=40), nullable=False),
            sa.Column("details", sa.Text(), nullable=True),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="open"),
            sa.Column("reviewed_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("moderator_note", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("reporter_user_id", "target_type", "target_id", name="uq_community_content_reporter_target"),
        )
    inspector = inspect(bind)
    indexes = {index["name"] for index in inspector.get_indexes("community_content_reports")}
    for column in ("target_type", "target_id", "reporter_user_id", "status", "created_at"):
        name = f"ix_community_content_reports_{column}"
        if name not in indexes:
            op.create_index(name, "community_content_reports", [column])

def downgrade() -> None:
    op.drop_table("community_content_reports")
