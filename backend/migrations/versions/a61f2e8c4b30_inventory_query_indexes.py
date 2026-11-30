"""Add indexes used by inventory and personal reservation queries.

Revision ID: a61f2e8c4b30
Revises: 28d9f673dcca
Create Date: 2026-11-28
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a61f2e8c4b30"
down_revision: Union[str, None] = "28d9f673dcca"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("full_name", sa.Text(), nullable=False, server_default=""),
    )
    op.create_index(
        "ix_holds_event_active_expiry",
        "holds",
        ["event_id", "expires_at"],
        postgresql_where="status = 'ACTIVE'",
    )
    op.create_index("ix_holds_user_created", "holds", ["user_id", "created_at"])
    op.create_index(
        "ix_bookings_event_confirmed",
        "bookings",
        ["event_id"],
        postgresql_where="status = 'CONFIRMED'",
    )
    op.create_index(
        "ix_bookings_user_created", "bookings", ["user_id", "created_at"]
    )
    op.create_table(
        "rate_limit_buckets",
        sa.Column("bucket_key", sa.String(length=64), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("bucket_key", "window_start"),
        sa.CheckConstraint("request_count > 0", name="ck_rate_limit_count_positive"),
    )


def downgrade() -> None:
    op.drop_table("rate_limit_buckets")
    op.drop_index("ix_bookings_user_created", table_name="bookings")
    op.drop_index("ix_bookings_event_confirmed", table_name="bookings")
    op.drop_index("ix_holds_user_created", table_name="holds")
    op.drop_index("ix_holds_event_active_expiry", table_name="holds")
    op.drop_column("users", "full_name")
