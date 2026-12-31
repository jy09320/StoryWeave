"""Persist the result of a private story start for retries."""

import sqlalchemy as sa
from alembic import op

revision = "0012a"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "story_start_requests",
        sa.Column("owner_id", sa.String(26), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("request_id", sa.String(128), primary_key=True),
        sa.Column("payload_hash", sa.String(64), nullable=False),
        sa.Column("project_id", sa.String(26), sa.ForeignKey("projects.id", ondelete="CASCADE"),
                  nullable=False, unique=True),
        sa.Column("chapter_id", sa.String(26), nullable=False),
        sa.Column("revision_id", sa.String(26), nullable=False),
        sa.Column("state_version", sa.Integer(), nullable=False),
        sa.Column("lookup_pending", sa.Boolean(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("story_start_requests")
