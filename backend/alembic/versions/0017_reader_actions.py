"""Private drafts, chapter-scoped requirements and atomic action receipts."""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reader_drafts",
        sa.Column("id", sa.String(26), primary_key=True),
        sa.Column("run_id", sa.String(26), sa.ForeignKey("reading_runs.id", ondelete="CASCADE"),
                  nullable=False, unique=True),
        sa.Column("draft_version", sa.Integer(), nullable=False),
        sa.Column("visible_seq", sa.Integer(), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
    )
    op.create_table(
        "reader_instructions",
        sa.Column("id", sa.String(26), primary_key=True),
        sa.Column("project_id", sa.String(26), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chapter_id", sa.String(26), sa.ForeignKey("chapters.id", ondelete="CASCADE")),
        sa.Column("after_id", sa.String(26), sa.ForeignKey("chapters.id", ondelete="CASCADE")),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("consumed_by", sa.String(26), sa.ForeignKey("story_revisions.id")),
    )
    op.create_index("ix_reader_instructions_project_id", "reader_instructions", ["project_id"])
    op.create_table(
        "reader_receipts",
        sa.Column("project_id", sa.String(26), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("request_id", sa.String(128), primary_key=True),
        sa.Column("run_id", sa.String(26), sa.ForeignKey("reading_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("payload_hash", sa.String(64), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
    )
    op.create_index("ix_reader_receipts_run_id", "reader_receipts", ["run_id"])


def downgrade() -> None:
    op.drop_table("reader_receipts")
    op.drop_table("reader_instructions")
    op.drop_table("reader_drafts")
