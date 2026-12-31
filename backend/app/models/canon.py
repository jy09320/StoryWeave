"""Private source works and the project-local changes to a pinned revision."""

from sqlalchemy import Boolean, ForeignKey, ForeignKeyConstraint, Integer, String, Text, UniqueConstraint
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

    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    # A pinned revision must survive until the story releases it.
    revision_id: Mapped[str] = mapped_column(ForeignKey("canon_revisions.id", ondelete="NO ACTION"), index=True)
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

    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    request_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    payload_hash: Mapped[str] = mapped_column(String(64))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), unique=True)
    chapter_id: Mapped[str] = mapped_column(String(26))
    revision_id: Mapped[str] = mapped_column(String(26))
    state_version: Mapped[int] = mapped_column(Integer)
    lookup_pending: Mapped[bool] = mapped_column(Boolean)
