"""add mood_checkins and resource_bookmarks tables

Revision ID: f3a9d1c2e4b5
Revises: e8b3c2d1f409
Create Date: 2026-12-04 01:15:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f3a9d1c2e4b5"
down_revision: str | Sequence[str] | None = "655fd5c76bd7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create mood_checkins and resource_bookmarks tables."""
    op.create_table(
        "mood_checkins",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("subject_type", sa.String(length=16), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("mood", sa.String(length=32), nullable=False),
        sa.Column("note_encrypted", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_mood_checkins_subject_created",
        "mood_checkins",
        ["subject_type", "subject_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "resource_bookmarks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("subject_type", sa.String(length=16), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["resource_id"], ["resources.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "subject_type",
            "subject_id",
            "resource_id",
            name="uq_resource_bookmark_actor",
        ),
    )
    op.create_index(
        "ix_resource_bookmarks_subject",
        "resource_bookmarks",
        ["subject_type", "subject_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_resource_bookmarks_resource_id"),
        "resource_bookmarks",
        ["resource_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop mood_checkins and resource_bookmarks tables."""
    op.drop_index(op.f("ix_resource_bookmarks_resource_id"), table_name="resource_bookmarks")
    op.drop_index("ix_resource_bookmarks_subject", table_name="resource_bookmarks")
    op.drop_table("resource_bookmarks")
    op.drop_index("ix_mood_checkins_subject_created", table_name="mood_checkins")
    op.drop_table("mood_checkins")
