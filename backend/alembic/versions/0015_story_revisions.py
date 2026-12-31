"""Versioned chapter heads and replaceable derived memory."""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "story_revisions",
        sa.Column("id", sa.String(26), primary_key=True),
        sa.Column("project_id", sa.String(26), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chapter_id", sa.String(26), nullable=False),
        sa.Column("previous_id", sa.String(26)),
        sa.Column("operation", sa.String(16), nullable=False),
        sa.Column("content", sa.Text()),
        sa.Column("plain_text", sa.Text()),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("archive", sa.JSON()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for column in ("project_id", "chapter_id"):
        op.create_index(f"ix_story_revisions_{column}", "story_revisions", [column])
    op.create_table(
        "story_heads",
        sa.Column("chapter_id", sa.String(26), sa.ForeignKey("chapters.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("revision_id", sa.String(26), sa.ForeignKey("story_revisions.id", ondelete="CASCADE"), nullable=False),
    )
    op.create_table(
        "reading_memories",
        sa.Column("project_id", sa.String(26), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("state_version", sa.Integer(), nullable=False),
        sa.Column("source_epoch", sa.Integer(), nullable=False),
        sa.Column("chapters", sa.JSON(), nullable=False),
        sa.Column("story", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("reading_memories")
    op.drop_table("story_heads")
    op.drop_table("story_revisions")
