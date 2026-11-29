"""Add likes, tracked shares and threaded community replies."""
from alembic import op
import sqlalchemy as sa

revision = "20261129_0007"
down_revision = "20261126_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("community_post_comments") as batch_op:
        batch_op.add_column(sa.Column("parent_comment_id", sa.Integer(), nullable=True))
        batch_op.create_index("ix_community_post_comments_parent_comment_id", ["parent_comment_id"])
        batch_op.create_foreign_key("fk_community_post_comments_parent_comment_id", "community_post_comments", ["parent_comment_id"], ["id"])
    for table, constraint in (("community_post_likes", "uq_community_post_like_user"), ("community_post_shares", "uq_community_post_share_user")):
        op.create_table(table, sa.Column("id", sa.Integer(), primary_key=True), sa.Column("post_id", sa.Integer(), sa.ForeignKey("community_posts.id"), nullable=False), sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("post_id", "user_id", name=constraint))
        op.create_index(f"ix_{table}_post_id", table, ["post_id"])
        op.create_index(f"ix_{table}_user_id", table, ["user_id"])


def downgrade() -> None:
    op.drop_table("community_post_shares")
    op.drop_table("community_post_likes")
    with op.batch_alter_table("community_post_comments") as batch_op:
        batch_op.drop_constraint("fk_community_post_comments_parent_comment_id", type_="foreignkey")
        batch_op.drop_index("ix_community_post_comments_parent_comment_id")
        batch_op.drop_column("parent_comment_id")
