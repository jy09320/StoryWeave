"""Durable reading work. A job's attempt number fences expired workers."""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.project import generate_ulid


class ReadingJob(Base):
    __tablename__ = "reading_jobs"
    __table_args__ = (
        UniqueConstraint("owner_id", "kind", "key"),
        Index("ix_reading_jobs_due", "status", "lease_until"),
    )

    id: Mapped[str] = mapped_column(String(26), primary_key=True, default=generate_ulid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(32))
    key: Mapped[str] = mapped_column(String(255))
    payload: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), default="queued")
    attempts: Mapped[int] = mapped_column(default=0)
    lease_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    result: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(String(64))


class StoryRevision(Base):
    """Append-only chapter snapshots survive chapter deletion until project deletion."""

    __tablename__ = "story_revisions"

    id: Mapped[str] = mapped_column(String(26), primary_key=True, default=generate_ulid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    chapter_id: Mapped[str] = mapped_column(String(26), index=True)
    previous_id: Mapped[str | None] = mapped_column(String(26))
    operation: Mapped[str] = mapped_column(String(16))
    content: Mapped[str | None]
    plain_text: Mapped[str | None]
    status: Mapped[str] = mapped_column(String(20))
    archive: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class StoryHead(Base):
    __tablename__ = "story_heads"

    chapter_id: Mapped[str] = mapped_column(ForeignKey("chapters.id", ondelete="CASCADE"), primary_key=True)
    revision_id: Mapped[str] = mapped_column(ForeignKey("story_revisions.id", ondelete="CASCADE"))


class ReadingMemory(Base):
    """Replaceable derived view, usable only for the matching binding and source epoch."""

    __tablename__ = "reading_memories"

    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    state_version: Mapped[int]
    source_epoch: Mapped[int]
    chapters: Mapped[dict] = mapped_column(JSON)
    story: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class ReadingRun(Base):
    """The idempotent queue entry owns one frozen candidate."""

    __tablename__ = "reading_runs"

    id: Mapped[str] = mapped_column(ForeignKey("reading_jobs.id", ondelete="CASCADE"), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    chapter_id: Mapped[str] = mapped_column(ForeignKey("chapters.id", ondelete="CASCADE"))
    snapshot: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), default="queued")
    last_seq: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReadingEvent(Base):
    __tablename__ = "reading_events"

    run_id: Mapped[str] = mapped_column(ForeignKey("reading_runs.id", ondelete="CASCADE"), primary_key=True)
    seq: Mapped[int] = mapped_column(primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON)


class ReaderDraft(Base):
    __tablename__ = "reader_drafts"

    id: Mapped[str] = mapped_column(String(26), primary_key=True, default=generate_ulid)
    run_id: Mapped[str] = mapped_column(ForeignKey("reading_runs.id", ondelete="CASCADE"), unique=True)
    draft_version: Mapped[int]
    visible_seq: Mapped[int]
    text: Mapped[str]


class ReaderInstruction(Base):
    """A one-shot instruction targets a chapter, or its predecessor until creation."""

    __tablename__ = "reader_instructions"

    id: Mapped[str] = mapped_column(String(26), primary_key=True, default=generate_ulid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    chapter_id: Mapped[str | None] = mapped_column(ForeignKey("chapters.id", ondelete="CASCADE"))
    after_id: Mapped[str | None] = mapped_column(ForeignKey("chapters.id", ondelete="CASCADE"))
    text: Mapped[str]
    consumed_by: Mapped[str | None] = mapped_column(ForeignKey("story_revisions.id"))


class ReaderReceipt(Base):
    __tablename__ = "reader_receipts"

    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    request_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("reading_runs.id", ondelete="CASCADE"), index=True)
    payload_hash: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSON)


class ProjectAsset(Base):
    """The receipt survives removal so a delayed retry cannot restore deleted entries."""

    __tablename__ = "project_assets"
    __table_args__ = (UniqueConstraint("owner_id", "request_id"),)

    id: Mapped[str] = mapped_column(String(26), primary_key=True, default=generate_ulid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    request_id: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(64))
    revision_id: Mapped[str | None] = mapped_column(String(26))
    state_version: Mapped[int]
    chapter_id: Mapped[str | None] = mapped_column(String(26))
    name: Mapped[str] = mapped_column(String(100))
    spec: Mapped[str] = mapped_column(String(24))
    source: Mapped[str] = mapped_column(String(8))
    removed: Mapped[bool] = mapped_column(default=False)


class ProjectAssetEntry(Base):
    __tablename__ = "project_asset_entries"
    __table_args__ = (UniqueConstraint("asset_id", "path"),)

    id: Mapped[str] = mapped_column(String(26), primary_key=True, default=generate_ulid)
    asset_id: Mapped[str] = mapped_column(ForeignKey("project_assets.id", ondelete="CASCADE"))
    path: Mapped[str] = mapped_column(String(128))
    position: Mapped[int]
    item: Mapped[dict] = mapped_column(JSON)
    visibility: Mapped[dict] = mapped_column(JSON)
