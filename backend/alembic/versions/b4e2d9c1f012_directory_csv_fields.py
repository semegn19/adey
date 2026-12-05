"""directory_csv_fields

Revision ID: b4e2d9c1f012
Revises: 91934f63ed6e
Create Date: 2026-12-01 06:16:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b4e2d9c1f012"
down_revision: str | Sequence[str] | None = "91934f63ed6e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("service_listings", sa.Column("external_ref", sa.String(length=64), nullable=True))
    op.add_column("service_listings", sa.Column("city", sa.String(length=100), nullable=True))
    op.add_column(
        "service_listings",
        sa.Column(
            "coordinate_precision",
            sa.String(length=32),
            server_default="none",
            nullable=False,
        ),
    )
    op.add_column("service_listings", sa.Column("services_summary", sa.Text(), nullable=True))
    op.add_column("service_listings", sa.Column("website", sa.String(length=500), nullable=True))
    op.add_column("service_listings", sa.Column("confidence", sa.String(length=16), nullable=True))
    op.create_index(
        op.f("ix_service_listings_external_ref"),
        "service_listings",
        ["external_ref"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_service_listings_external_ref"), table_name="service_listings")
    op.drop_column("service_listings", "confidence")
    op.drop_column("service_listings", "website")
    op.drop_column("service_listings", "services_summary")
    op.drop_column("service_listings", "coordinate_precision")
    op.drop_column("service_listings", "city")
    op.drop_column("service_listings", "external_ref")
