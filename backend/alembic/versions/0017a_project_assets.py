"""Story-local card imports, including stories without a canon pin."""
import sqlalchemy as sa
from alembic import op

revision = "0017a"
down_revision = "0017"
branch_labels = None
depends_on = None

MODES = {"project_bindings": "binding_pin_mode", "story_start_requests": "receipt_pin_mode"}


def upgrade():
    for table, constraint in MODES.items():
        op.add_column(table, sa.Column("project_only", sa.Boolean(), nullable=False, server_default=sa.false()))
        op.alter_column(table, "revision_id", nullable=True)
        op.create_check_constraint(constraint, table, "project_only = (revision_id IS NULL)")
    op.add_column("project_bindings", sa.Column("asset_epoch", sa.Integer(), nullable=False, server_default="0"))
    op.create_table(
        "project_assets",
        sa.Column("id", sa.String(26), primary_key=True),
        sa.Column("project_id", sa.String(26), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.String(26), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("request_id", sa.String(128), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("revision_id", sa.String(26)),
        sa.Column("state_version", sa.Integer(), nullable=False),
        sa.Column("chapter_id", sa.String(26)),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("spec", sa.String(24), nullable=False),
        sa.Column("source", sa.String(8), nullable=False),
        sa.Column("removed", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("owner_id", "request_id"),
    )
    op.create_index("ix_project_assets_project_id", "project_assets", ["project_id"])
    op.create_table(
        "project_asset_entries",
        sa.Column("id", sa.String(26), primary_key=True),
        sa.Column("asset_id", sa.String(26), sa.ForeignKey("project_assets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("path", sa.String(128), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("item", sa.JSON(), nullable=False),
        sa.Column("visibility", sa.JSON(), nullable=False),
        sa.UniqueConstraint("asset_id", "path"),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM project_assets) OR "
                                    "EXISTS (SELECT 1 FROM project_bindings WHERE project_only)")):
        raise RuntimeError("Preserve local stories and imports before reverting 0017a")
    op.drop_table("project_asset_entries")
    op.drop_table("project_assets")
    op.drop_column("project_bindings", "asset_epoch")
    for table, constraint in MODES.items():
        op.drop_constraint(constraint, table, type_="check")
        op.alter_column(table, "revision_id", nullable=False)
        op.drop_column(table, "project_only")
