"""add external_ref, external_links, and tags to resources

Revision ID: e8b3c2d1f409
Revises: d7c1e4a9b302
Create Date: 2026-12-02 16:45:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "e8b3c2d1f409"
down_revision: str | Sequence[str] | None = "d7c1e4a9b302"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add external_ref, external_links, and tags columns to resources."""
    op.add_column("resources", sa.Column("external_ref", sa.String(length=64), nullable=True))
    op.add_column(
        "resources",
        sa.Column(
            "external_links",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "resources",
        sa.Column(
            "tags",
            postgresql.ARRAY(sa.String(length=64)),
            nullable=False,
            server_default=sa.text("'{}'::varchar[]"),
        ),
    )
    op.create_index(op.f("ix_resources_external_ref"), "resources", ["external_ref"], unique=True)


def downgrade() -> None:
    """Drop external_ref, external_links, and tags columns from resources."""
    op.drop_index(op.f("ix_resources_external_ref"), table_name="resources")
    op.drop_column("resources", "tags")
    op.drop_column("resources", "external_links")
    op.drop_column("resources", "external_ref")
