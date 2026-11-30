"""Create shared authentication rate limit buckets."""

from alembic import op
import sqlalchemy as sa


revision = "c7d91a2e4f60"
down_revision = "b9c6d1a4e735"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The table may have been provisioned manually while recovering an existing project.
    if sa.inspect(op.get_bind()).has_table("rate_limit_buckets"):
        return
    op.create_table(
        "rate_limit_buckets",
        sa.Column("bucket_key", sa.String(length=64), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.CheckConstraint("request_count > 0", name="ck_rate_limit_count_positive"),
        sa.PrimaryKeyConstraint("bucket_key", "window_start"),
    )


def downgrade() -> None:
    op.drop_table("rate_limit_buckets")
