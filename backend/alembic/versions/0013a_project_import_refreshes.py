"""Keep new project confirmation IDs separate from immutable source data."""

import sqlalchemy as sa
from alembic import op

revision = "0013a"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "project_import_refreshes",
        sa.Column("id", sa.String(26), primary_key=True),
        sa.Column("source_id", sa.String(26), sa.ForeignKey("canon_sources.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("state_version", sa.Integer(), nullable=False),
        sa.Column("conflicts", sa.JSON(), nullable=False),
        sa.UniqueConstraint("source_id", "state_version"),
    )


def downgrade() -> None:
    op.drop_table("project_import_refreshes")
