"""drop preferred_contact_method and add public consultation profile fields

Revision ID: c9f1a2b3d4e5
Revises: b2c3d4e5f6a7
Create Date: 2026-12-04 12:10:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "c9f1a2b3d4e5"
down_revision: str | Sequence[str] | None = "b2c3d4e5f6a7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Drop preferred_contact_method and add public professional columns."""
    op.drop_column("assistance_requests", "preferred_contact_method")
    op.add_column(
        "professional_profiles",
        sa.Column("display_name", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "professional_profiles",
        sa.Column("photo_url", sa.String(length=300), nullable=True),
    )
    op.add_column(
        "professional_profiles",
        sa.Column("public_contact", sa.String(length=200), nullable=True),
    )
    op.add_column(
        "professional_profiles",
        sa.Column("location_text", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "professional_profiles",
        sa.Column(
            "languages",
            postgresql.ARRAY(sa.String(length=32)),
            nullable=False,
            server_default=sa.text("'{}'::varchar[]"),
        ),
    )


def downgrade() -> None:
    """Restore preferred_contact_method and drop public professional columns."""
    op.drop_column("professional_profiles", "languages")
    op.drop_column("professional_profiles", "location_text")
    op.drop_column("professional_profiles", "public_contact")
    op.drop_column("professional_profiles", "photo_url")
    op.drop_column("professional_profiles", "display_name")
    op.add_column(
        "assistance_requests",
        sa.Column(
            "preferred_contact_method",
            sa.String(length=32),
            nullable=False,
            server_default="phone",
        ),
    )
    op.alter_column("assistance_requests", "preferred_contact_method", server_default=None)
