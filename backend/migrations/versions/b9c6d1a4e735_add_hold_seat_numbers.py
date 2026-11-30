"""Persist selected seat identities on holds."""

from alembic import op
import sqlalchemy as sa


revision = "b9c6d1a4e735"
down_revision = "a61f2e8c4b30"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "holds",
        sa.Column("seat_numbers", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )


def downgrade() -> None:
    op.drop_column("holds", "seat_numbers")
