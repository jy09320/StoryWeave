"""Frozen reading candidates and ordered checked events."""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reading_runs",
        sa.Column("id", sa.String(26), sa.ForeignKey("reading_jobs.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("owner_id", sa.String(26), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.String(26), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chapter_id", sa.String(26), sa.ForeignKey("chapters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("last_seq", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for column in ("owner_id", "project_id"):
        op.create_index(f"ix_reading_runs_{column}", "reading_runs", [column])
    op.create_table(
        "reading_events",
        sa.Column("run_id", sa.String(26), sa.ForeignKey("reading_runs.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("seq", sa.Integer(), primary_key=True),
        sa.Column("payload", sa.JSON(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("reading_events")
    op.drop_table("reading_runs")
