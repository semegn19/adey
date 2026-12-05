"""add organization_id column to conversations for institutional support chat

Revision ID: e3f4a5b6c7d8
Revises: d2e3f4a5b6c7
Create Date: 2026-12-04 13:10:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e3f4a5b6c7d8"
down_revision: str | Sequence[str] | None = "d2e3f4a5b6c7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add nullable organization_id FK column and index on conversations."""
    op.add_column(
        "conversations",
        sa.Column("organization_id", sa.Uuid(), nullable=True),
    )
    op.create_index(
        "ix_conversations_organization_id",
        "conversations",
        ["organization_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_conversations_organization_id_organizations",
        "conversations",
        "organizations",
        ["organization_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    """Drop organization_id FK, index, and column from conversations."""
    op.drop_constraint(
        "fk_conversations_organization_id_organizations",
        "conversations",
        type_="foreignkey",
    )
    op.drop_index("ix_conversations_organization_id", table_name="conversations")
    op.drop_column("conversations", "organization_id")
