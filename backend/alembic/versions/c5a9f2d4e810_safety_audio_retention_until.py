"""add safety_events.audio_retention_until for automated TTL purge

Revision ID: c5a9f2d4e810
Revises: b4e2d9c1f012
Create Date: 2026-12-02 14:15:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c5a9f2d4e810"
down_revision: str | Sequence[str] | None = "b4e2d9c1f012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add nullable audio_retention_until column to safety_events."""
    op.add_column(
        "safety_events",
        sa.Column("audio_retention_until", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Drop audio_retention_until column from safety_events."""
    op.drop_column("safety_events", "audio_retention_until")
