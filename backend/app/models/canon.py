"""Private source works and the project-local changes to a pinned revision."""

from datetime import datetime

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.project import generate_ulid


class CanonLibrary(Base):
    __tablename__ = "canon_libraries"

    id: Mapped[str] = mapped_column(String(26), primary_key=True, default=generate_ulid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    edition: Mapped[str] = mapped_column(String(200))


class CanonRevision(Base):
    __tablename__ = "canon_revisions"
    __table_args__ = (
        # Parent references cannot cross either accounts or adaptations.
        UniqueConstraint("library_id", "id", name="uq_canon_revision_library_id"),
        ForeignKeyConstraint(
            ["library_id", "parent_id"],
            ["canon_revisions.library_id", "canon_revisions.id"],
            name="fk_canon_revision_parent",
        ),
    )

    id: Mapped[str] = mapped_column(String(26), primary_key=True, default=generate_ulid)
    library_id: Mapped[str] = mapped_column(ForeignKey("canon_libraries.id", ondelete="CASCADE"))
    parent_id: Mapped[str | None] = mapped_column(String(26))
    status: Mapped[str] = mapped_column(String(20), default="empty")


class ProjectBinding(Base):
    __tablename__ = "project_bindings"
    __table_args__ = (
        CheckConstraint("project_only = (revision_id IS NULL)", name="binding_pin_mode"),
        CheckConstraint("mode IN ('serial', 'short')", name="binding_story_mode"),
    )
    mode: Mapped[str] = mapped_column(String(8), default="serial", server_default="serial")
    project_only: Mapped[bool] = mapped_column(default=False, server_default="false")
    asset_epoch: Mapped[int] = mapped_column(default=0, server_default="0")

    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    # A pinned revision must survive until the story releases it.
    revision_id: Mapped[str | None] = mapped_column(ForeignKey("canon_revisions.id", ondelete="NO ACTION"), index=True)
    canon_cutoff: Mapped[int | None] = mapped_column(Integer)
    divergence_at: Mapped[int | None] = mapped_column(Integer)
    state_version: Mapped[int] = mapped_column(Integer, default=0)


class ProjectRule(Base):
    __tablename__ = "project_rules"

    id: Mapped[str] = mapped_column(String(26), primary_key=True, default=generate_ulid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[str] = mapped_column(String(26))
    field: Mapped[str] = mapped_column(String(100))
    value: Mapped[str] = mapped_column(Text)
    valid_from: Mapped[int] = mapped_column(Integer, default=0)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)


class StoryStartRequest(Base):
    """The original response remains stable after a binding or chapter changes."""

    __tablename__ = "story_start_requests"
    __table_args__ = (CheckConstraint("project_only = (revision_id IS NULL)", name="receipt_pin_mode"),)
    project_only: Mapped[bool] = mapped_column(default=False, server_default="false")

    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    request_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    payload_hash: Mapped[str] = mapped_column(String(64))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), unique=True)
    chapter_id: Mapped[str] = mapped_column(String(26))
    revision_id: Mapped[str | None] = mapped_column(String(26))
    state_version: Mapped[int] = mapped_column(Integer)
    lookup_pending: Mapped[bool] = mapped_column(Boolean)


class CanonSource(Base):
    """One immutable import and its preview. Library imports survive the originating story."""

    __tablename__ = "canon_sources"

    id: Mapped[str] = mapped_column(String(26), primary_key=True, default=generate_ulid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    revision_id: Mapped[str] = mapped_column(ForeignKey("canon_revisions.id", ondelete="CASCADE"))
    candidate_revision_id: Mapped[str | None] = mapped_column(
        ForeignKey("canon_revisions.id", ondelete="CASCADE"), index=True,
    )
    dedup_key: Mapped[str] = mapped_column(String(64), unique=True)
    source_kind: Mapped[str] = mapped_column(String(20))
    source_version: Mapped[str] = mapped_column(String(200))
    location: Mapped[str] = mapped_column(Text)
    permission: Mapped[str] = mapped_column(Text)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    text: Mapped[str] = mapped_column(Text)
    preview: Mapped[dict] = mapped_column(JSON)
    applied: Mapped[bool] = mapped_column(Boolean, default=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class ProjectImportRefresh(Base):
    """Only the project state and conflicts differ from the immutable source preview."""

    __tablename__ = "project_import_refreshes"
    __table_args__ = (UniqueConstraint("source_id", "state_version"),)

    id: Mapped[str] = mapped_column(String(26), primary_key=True, default=generate_ulid)
    source_id: Mapped[str] = mapped_column(ForeignKey("canon_sources.id", ondelete="CASCADE"))
    state_version: Mapped[int] = mapped_column(Integer)
    conflicts: Mapped[list[str]] = mapped_column(JSON)


class CanonEntity(Base):
    __tablename__ = "canon_entities"
    __table_args__ = (UniqueConstraint("library_id", "external_id"),)

    id: Mapped[str] = mapped_column(String(26), primary_key=True, default=generate_ulid)
    library_id: Mapped[str] = mapped_column(ForeignKey("canon_libraries.id", ondelete="CASCADE"))
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    external_id: Mapped[str | None] = mapped_column(String(200))
    name: Mapped[str] = mapped_column(String(100))


class CanonFact(Base):
    __tablename__ = "canon_facts"

    id: Mapped[str] = mapped_column(String(26), primary_key=True, default=generate_ulid)
    subject_id: Mapped[str] = mapped_column(ForeignKey("canon_entities.id", ondelete="CASCADE"), index=True)
    field: Mapped[str] = mapped_column(String(100))
    value: Mapped[str] = mapped_column(Text)
    valid_from: Mapped[int] = mapped_column(Integer)
    valid_until: Mapped[int | None] = mapped_column(Integer)
    knowers: Mapped[list[str]] = mapped_column(JSON)


class CanonEvidence(Base):
    __tablename__ = "canon_evidence"

    id: Mapped[str] = mapped_column(String(26), primary_key=True, default=generate_ulid)
    source_id: Mapped[str] = mapped_column(ForeignKey("canon_sources.id", ondelete="CASCADE"), index=True)
    fact_id: Mapped[str] = mapped_column(ForeignKey("canon_facts.id", ondelete="CASCADE"), index=True)
    paragraph: Mapped[int] = mapped_column(Integer)
    start: Mapped[int] = mapped_column(Integer)
    end: Mapped[int] = mapped_column(Integer)
