"""Durable reading queue with account-scoped idempotency and recoverable leases."""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reading_jobs",
        sa.Column("id", sa.String(26), primary_key=True),
        sa.Column("owner_id", sa.String(26), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("key", sa.String(255), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("lease_until", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("result", sa.JSON()),
        sa.Column("error", sa.String(64)),
        sa.UniqueConstraint("owner_id", "kind", "key"),
    )
    op.create_index("ix_reading_jobs_due", "reading_jobs", ["status", "lease_until"])


def downgrade() -> None:
    op.drop_table("reading_jobs")
