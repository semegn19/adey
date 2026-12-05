"""add forum_post_likes table

Revision ID: a1b2c3d4e5f6
Revises: f3a9d1c2e4b5
Create Date: 2026-12-04 01:40:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a1b2c3d4e5f6"
down_revision: str | Sequence[str] | None = "f3a9d1c2e4b5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create forum_post_likes table."""
    op.create_table(
        "forum_post_likes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["post_id"], ["forum_posts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["user_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("post_id", "user_id", name="uq_forum_post_like"),
    )
    op.create_index(op.f("ix_forum_post_likes_post_id"), "forum_post_likes", ["post_id"], unique=False)
    op.create_index(op.f("ix_forum_post_likes_user_id"), "forum_post_likes", ["user_id"], unique=False)


def downgrade() -> None:
    """Drop forum_post_likes table."""
    op.drop_index(op.f("ix_forum_post_likes_user_id"), table_name="forum_post_likes")
    op.drop_index(op.f("ix_forum_post_likes_post_id"), table_name="forum_post_likes")
    op.drop_table("forum_post_likes")
