"""add details field to walking_buddy_requests

Revision ID: d2e3f4a5b6c7
Revises: c9f1a2b3d4e5
Create Date: 2026-12-04 12:46:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d2e3f4a5b6c7"
down_revision: str | Sequence[str] | None = "c9f1a2b3d4e5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add nullable details column to walking_buddy_requests."""
    op.add_column(
        "walking_buddy_requests",
        sa.Column("details", sa.String(length=500), nullable=True),
    )


def downgrade() -> None:
    """Drop details column from walking_buddy_requests."""
    op.drop_column("walking_buddy_requests", "details")
