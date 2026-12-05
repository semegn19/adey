"""add assistance_requests.help_category and safety_events.region for policymaker analytics

Revision ID: g5c6d7e8f9a0
Revises: c4d6e8f0a2b4
Create Date: 2026-12-05 11:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "g5c6d7e8f9a0"
down_revision: str | Sequence[str] | None = "c4d6e8f0a2b4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add privacy-safe category and region summary columns."""
    op.add_column(
        "assistance_requests",
        sa.Column("help_category", sa.String(length=48), nullable=True),
    )
    op.create_index(
        op.f("ix_assistance_requests_help_category"),
        "assistance_requests",
        ["help_category"],
        unique=False,
    )
    op.add_column(
        "safety_events",
        sa.Column("region", sa.String(length=100), nullable=True),
    )
    op.create_index(
        op.f("ix_safety_events_region"),
        "safety_events",
        ["region"],
        unique=False,
    )


def downgrade() -> None:
    """Drop privacy-safe category and region summary columns."""
    op.drop_index(op.f("ix_safety_events_region"), table_name="safety_events")
    op.drop_column("safety_events", "region")
    op.drop_index(op.f("ix_assistance_requests_help_category"), table_name="assistance_requests")
    op.drop_column("assistance_requests", "help_category")
