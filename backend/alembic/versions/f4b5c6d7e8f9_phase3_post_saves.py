"""add forum_post_saves table

Revision ID: f4b5c6d7e8f9
Revises: e3f4a5b6c7d8
Create Date: 2026-12-05 01:48:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f4b5c6d7e8f9"
down_revision: str | Sequence[str] | None = "e3f4a5b6c7d8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create forum_post_saves table."""
    op.create_table(
        "forum_post_saves",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["post_id"], ["forum_posts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["user_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("post_id", "user_id", name="uq_forum_post_save"),
    )
    op.create_index(
        op.f("ix_forum_post_saves_post_id"), "forum_post_saves", ["post_id"], unique=False
    )
    op.create_index(
        op.f("ix_forum_post_saves_user_id"), "forum_post_saves", ["user_id"], unique=False
    )


def downgrade() -> None:
    """Drop forum_post_saves table."""
    op.drop_index(op.f("ix_forum_post_saves_user_id"), table_name="forum_post_saves")
    op.drop_index(op.f("ix_forum_post_saves_post_id"), table_name="forum_post_saves")
    op.drop_table("forum_post_saves")
