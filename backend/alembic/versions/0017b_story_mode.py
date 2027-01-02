"""Preserve the story's default reading mode independently of each run."""
import sqlalchemy as sa
from alembic import op

revision = "0017b"
down_revision = "0017a"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("project_bindings", sa.Column("mode", sa.String(8), nullable=False, server_default="serial"))
    op.create_check_constraint("binding_story_mode", "project_bindings", "mode IN ('serial', 'short')")


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM project_bindings WHERE mode = 'short') "
                                    "OR EXISTS (SELECT 1 FROM reading_runs WHERE snapshot->>'mode' = 'short')")):
        raise RuntimeError("Preserve short stories and runs before reverting 0017b")
    op.drop_constraint("binding_story_mode", "project_bindings", type_="check")
    op.drop_column("project_bindings", "mode")
