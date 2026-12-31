"""Persist source previews and grounded, revision-specific evidence."""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012a"
branch_labels = None
depends_on = None


def _id():
    return sa.Column("id", sa.String(26), primary_key=True)


def _ref(name, table, nullable=False):
    return sa.Column(name, sa.String(26), sa.ForeignKey(f"{table}.id", ondelete="CASCADE"), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "canon_sources", _id(), _ref("owner_id", "users"), _ref("project_id", "projects", True),
        _ref("revision_id", "canon_revisions"), _ref("candidate_revision_id", "canon_revisions", True),
        sa.Column("dedup_key", sa.String(64), unique=True, nullable=False),
        sa.Column("source_kind", sa.String(20), nullable=False),
        sa.Column("source_version", sa.String(200), nullable=False),
        sa.Column("location", sa.Text(), nullable=False),
        sa.Column("permission", sa.Text(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("preview", sa.JSON(), nullable=False),
        sa.Column("applied", sa.Boolean(), nullable=False),
        sa.Column("revoked", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_canon_sources_candidate_revision_id", "canon_sources", ["candidate_revision_id"])
    op.create_table(
        "canon_entities", _id(), _ref("library_id", "canon_libraries"), _ref("project_id", "projects", True),
        sa.Column("external_id", sa.String(200)),
        sa.Column("name", sa.String(100), nullable=False),
        sa.UniqueConstraint("library_id", "external_id"),
    )
    op.create_table(
        "canon_facts", _id(), _ref("subject_id", "canon_entities"),
        sa.Column("field", sa.String(100), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Integer(), nullable=False),
        sa.Column("valid_until", sa.Integer()),
        sa.Column("knowers", sa.JSON(), nullable=False),
    )
    op.create_index("ix_canon_facts_subject_id", "canon_facts", ["subject_id"])
    op.create_table(
        "canon_evidence", _id(), _ref("source_id", "canon_sources"), _ref("fact_id", "canon_facts"),
        sa.Column("paragraph", sa.Integer(), nullable=False),
        sa.Column("start", sa.Integer(), nullable=False),
        sa.Column("end", sa.Integer(), nullable=False),
    )
    for column in ("source_id", "fact_id"):
        op.create_index(f"ix_canon_evidence_{column}", "canon_evidence", [column])


def downgrade() -> None:
    for table in ("canon_evidence", "canon_facts", "canon_entities", "canon_sources"):
        op.drop_table(table)
