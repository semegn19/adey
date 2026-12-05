"""FR-104 nearby-user SOS models and columns

Revision ID: d7c1e4a9b302
Revises: c5a9f2d4e810
Create Date: 2026-12-02 16:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d7c1e4a9b302"
down_revision: str | Sequence[str] | None = "c5a9f2d4e810"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create nearby_responder_presences and add FR-104 columns to safety tables."""
    op.add_column("safety_events", sa.Column("anchor_lat_encrypted", sa.Text(), nullable=True))
    op.add_column("safety_events", sa.Column("anchor_lng_encrypted", sa.Text(), nullable=True))
    op.add_column(
        "safety_events",
        sa.Column("nearby_broadcast_sent_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.add_column(
        "alert_deliveries",
        sa.Column("distance_band", sa.String(length=32), nullable=True),
    )
    op.add_column("alert_deliveries", sa.Column("coarse_lat", sa.Float(), nullable=True))
    op.add_column("alert_deliveries", sa.Column("coarse_lng", sa.Float(), nullable=True))
    op.add_column(
        "alert_deliveries",
        sa.Column("response_action", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "alert_deliveries",
        sa.Column(
            "live_distance_agreed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "alert_deliveries",
        sa.Column("last_distance_meters", sa.Integer(), nullable=True),
    )

    op.create_table(
        "nearby_responder_presences",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("lat_coarse", sa.Float(), nullable=False),
        sa.Column("lng_coarse", sa.Float(), nullable=False),
        sa.Column("radius_meters", sa.Integer(), nullable=False),
        sa.Column("is_available", sa.Boolean(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["user_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_index(
        op.f("ix_nearby_responder_presences_is_available"),
        "nearby_responder_presences",
        ["is_available"],
        unique=False,
    )
    op.create_index(
        op.f("ix_nearby_responder_presences_expires_at"),
        "nearby_responder_presences",
        ["expires_at"],
        unique=False,
    )


def downgrade() -> None:
    """Drop FR-104 tables and columns."""
    op.drop_index(
        op.f("ix_nearby_responder_presences_expires_at"),
        table_name="nearby_responder_presences",
    )
    op.drop_index(
        op.f("ix_nearby_responder_presences_is_available"),
        table_name="nearby_responder_presences",
    )
    op.drop_table("nearby_responder_presences")

    op.drop_column("alert_deliveries", "last_distance_meters")
    op.drop_column("alert_deliveries", "live_distance_agreed")
    op.drop_column("alert_deliveries", "response_action")
    op.drop_column("alert_deliveries", "coarse_lng")
    op.drop_column("alert_deliveries", "coarse_lat")
    op.drop_column("alert_deliveries", "distance_band")

    op.drop_column("safety_events", "nearby_broadcast_sent_at")
    op.drop_column("safety_events", "anchor_lng_encrypted")
    op.drop_column("safety_events", "anchor_lat_encrypted")
