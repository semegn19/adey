"""add structured encrypted fields to incident_diary_entries

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-04 01:50:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b2c3d4e5f6a7"
down_revision: str | Sequence[str] | None = "a1b2c3d4e5f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add nullable category and encrypted structured fields to incident_diary_entries."""
    op.add_column(
        "incident_diary_entries",
        sa.Column("category", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "incident_diary_entries",
        sa.Column("person_encrypted", sa.Text(), nullable=True),
    )
    op.add_column(
        "incident_diary_entries",
        sa.Column("relationship_encrypted", sa.Text(), nullable=True),
    )
    op.add_column(
        "incident_diary_entries",
        sa.Column("witnesses_encrypted", sa.Text(), nullable=True),
    )
    op.add_column(
        "incident_diary_entries",
        sa.Column("impact_encrypted", sa.Text(), nullable=True),
    )
    op.add_column(
        "incident_diary_entries",
        sa.Column("next_steps_encrypted", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    """Drop structured columns from incident_diary_entries."""
    op.drop_column("incident_diary_entries", "next_steps_encrypted")
    op.drop_column("incident_diary_entries", "impact_encrypted")
    op.drop_column("incident_diary_entries", "witnesses_encrypted")
    op.drop_column("incident_diary_entries", "relationship_encrypted")
    op.drop_column("incident_diary_entries", "person_encrypted")
    op.drop_column("incident_diary_entries", "category")
