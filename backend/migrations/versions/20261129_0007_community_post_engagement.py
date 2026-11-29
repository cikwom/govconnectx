"""Add likes, tracked shares and threaded community replies."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "20261129_0007"
down_revision = "20261126_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    comment_columns = {column["name"] for column in inspector.get_columns("community_post_comments")}
    if "parent_comment_id" not in comment_columns:
        op.execute("ALTER TABLE community_post_comments ADD COLUMN parent_comment_id INTEGER REFERENCES community_post_comments(id)")
    inspector = inspect(bind)
    comment_indexes = {index["name"] for index in inspector.get_indexes("community_post_comments")}
    if "ix_community_post_comments_parent_comment_id" not in comment_indexes:
        op.create_index("ix_community_post_comments_parent_comment_id", "community_post_comments", ["parent_comment_id"])

    for table, constraint in (("community_post_likes", "uq_community_post_like_user"), ("community_post_shares", "uq_community_post_share_user")):
        inspector = inspect(bind)
        if table not in inspector.get_table_names():
            op.create_table(
                table,
                sa.Column("id", sa.Integer(), primary_key=True),
                sa.Column("post_id", sa.Integer(), sa.ForeignKey("community_posts.id"), nullable=False),
                sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
                sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
                sa.UniqueConstraint("post_id", "user_id", name=constraint),
            )
        inspector = inspect(bind)
        indexes = {index["name"] for index in inspector.get_indexes(table)}
        for column in ("post_id", "user_id"):
            index_name = f"ix_{table}_{column}"
            if index_name not in indexes:
                op.create_index(index_name, table, [column])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())
    for table in ("community_post_shares", "community_post_likes"):
        if table in tables:
            op.drop_table(table)
    inspector = inspect(bind)
    if "community_post_comments" in inspector.get_table_names():
        indexes = {index["name"] for index in inspector.get_indexes("community_post_comments")}
        if "ix_community_post_comments_parent_comment_id" in indexes:
            op.drop_index("ix_community_post_comments_parent_comment_id", table_name="community_post_comments")
        columns = {column["name"] for column in inspector.get_columns("community_post_comments")}
        if "parent_comment_id" in columns:
            op.execute("ALTER TABLE community_post_comments DROP COLUMN parent_comment_id")
