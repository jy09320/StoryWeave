"""Private canon libraries and optional per-project bindings."""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "canon_libraries",
        sa.Column("id", sa.String(26), primary_key=True),
        sa.Column("owner_id", sa.String(26), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("edition", sa.String(200), nullable=False),
    )
    op.create_index("ix_canon_libraries_owner_id", "canon_libraries", ["owner_id"])
    op.create_table(
        "canon_revisions",
        sa.Column("id", sa.String(26), primary_key=True),
        sa.Column("library_id", sa.String(26), sa.ForeignKey("canon_libraries.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parent_id", sa.String(26)),
        sa.Column("status", sa.String(20), nullable=False),
        sa.UniqueConstraint("library_id", "id", name="uq_canon_revision_library_id"),
        sa.ForeignKeyConstraint(
            ["library_id", "parent_id"],
            ["canon_revisions.library_id", "canon_revisions.id"],
            name="fk_canon_revision_parent",
        ),
    )
    op.create_table(
        "project_bindings",
        sa.Column("project_id", sa.String(26), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("revision_id", sa.String(26), sa.ForeignKey("canon_revisions.id", ondelete="NO ACTION"), nullable=False),
        sa.Column("canon_cutoff", sa.Integer()),
        sa.Column("divergence_at", sa.Integer()),
        sa.Column("state_version", sa.Integer(), nullable=False),
    )
    op.create_index("ix_project_bindings_revision_id", "project_bindings", ["revision_id"])
    op.create_table(
        "project_rules",
        sa.Column("id", sa.String(26), primary_key=True),
        sa.Column("project_id", sa.String(26), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subject_id", sa.String(26), nullable=False),
        sa.Column("field", sa.String(100), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Integer(), nullable=False),
        sa.Column("locked", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_project_rules_project_id", "project_rules", ["project_id"])


def downgrade() -> None:
    op.drop_table("project_rules")
    op.drop_table("project_bindings")
    op.drop_table("canon_revisions")
    op.drop_table("canon_libraries")
