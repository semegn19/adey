"""Phase 3: encrypt user contact info (with blind indexes) and location coordinates.

Revision ID: b3c5d7e9f1a2
Revises: a2c4e6f8b0d1
Create Date: 2026-12-05 04:25:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.core.security import FieldEncryptor, blind_index

# revision identifiers, used by Alembic.
revision: str = "b3c5d7e9f1a2"
down_revision: str | None = "a2c4e6f8b0d1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "user_accounts",
        sa.Column("phone_encrypted", sa.String(length=512), nullable=True),
    )
    op.add_column(
        "user_accounts",
        sa.Column("email_encrypted", sa.String(length=512), nullable=True),
    )
    op.add_column("user_accounts", sa.Column("phone_hash", sa.String(length=64), nullable=True))
    op.add_column("user_accounts", sa.Column("email_hash", sa.String(length=64), nullable=True))

    conn = op.get_bind()
    encryptor = FieldEncryptor()
    user_rows = conn.execute(sa.text("SELECT id, phone, email FROM user_accounts")).fetchall()
    for row in user_rows:
        phone_val = row.phone.strip() if isinstance(row.phone, str) and row.phone.strip() else None
        email_val = (
            row.email.strip().lower() if isinstance(row.email, str) and row.email.strip() else None
        )
        conn.execute(
            sa.text(
                "UPDATE user_accounts SET phone_encrypted = :pe, email_encrypted = :ee, "
                "phone_hash = :ph, email_hash = :eh WHERE id = :uid"
            ),
            {
                "pe": encryptor.encrypt_text(phone_val) if phone_val else None,
                "ee": encryptor.encrypt_text(email_val) if email_val else None,
                "ph": blind_index(phone_val) if phone_val else None,
                "eh": blind_index(email_val) if email_val else None,
                "uid": row.id,
            },
        )

    op.create_index("ix_user_accounts_phone_hash", "user_accounts", ["phone_hash"], unique=True)
    op.create_index("ix_user_accounts_email_hash", "user_accounts", ["email_hash"], unique=True)
    op.execute("ALTER TABLE user_accounts DROP CONSTRAINT IF EXISTS user_accounts_phone_key")
    op.execute("ALTER TABLE user_accounts DROP CONSTRAINT IF EXISTS user_accounts_email_key")
    op.execute("DROP INDEX IF EXISTS ix_user_accounts_phone")
    op.execute("DROP INDEX IF EXISTS ix_user_accounts_email")
    op.drop_column("user_accounts", "phone")
    op.drop_column("user_accounts", "email")

    op.add_column(
        "location_share_sessions",
        sa.Column("last_lat_encrypted", sa.String(length=512), nullable=True),
    )
    op.add_column(
        "location_share_sessions",
        sa.Column("last_lng_encrypted", sa.String(length=512), nullable=True),
    )
    loc_rows = conn.execute(
        sa.text("SELECT id, last_lat, last_lng FROM location_share_sessions")
    ).fetchall()
    for row in loc_rows:
        conn.execute(
            sa.text(
                "UPDATE location_share_sessions SET last_lat_encrypted = :lat, "
                "last_lng_encrypted = :lng WHERE id = :lid"
            ),
            {
                "lat": encryptor.encrypt_text(str(float(row.last_lat)))
                if row.last_lat is not None
                else None,
                "lng": encryptor.encrypt_text(str(float(row.last_lng)))
                if row.last_lng is not None
                else None,
                "lid": row.id,
            },
        )
    op.drop_column("location_share_sessions", "last_lat")
    op.drop_column("location_share_sessions", "last_lng")


def downgrade() -> None:
    op.add_column("location_share_sessions", sa.Column("last_lat", sa.Float(), nullable=True))
    op.add_column("location_share_sessions", sa.Column("last_lng", sa.Float(), nullable=True))
    op.drop_column("location_share_sessions", "last_lng_encrypted")
    op.drop_column("location_share_sessions", "last_lat_encrypted")

    op.add_column("user_accounts", sa.Column("phone", sa.String(length=32), nullable=True))
    op.add_column("user_accounts", sa.Column("email", sa.String(length=255), nullable=True))
    op.create_index("ix_user_accounts_phone", "user_accounts", ["phone"], unique=True)
    op.create_index("ix_user_accounts_email", "user_accounts", ["email"], unique=True)
    op.drop_index("ix_user_accounts_email_hash", table_name="user_accounts")
    op.drop_index("ix_user_accounts_phone_hash", table_name="user_accounts")
    op.drop_column("user_accounts", "email_hash")
    op.drop_column("user_accounts", "phone_hash")
    op.drop_column("user_accounts", "email_encrypted")
    op.drop_column("user_accounts", "phone_encrypted")
