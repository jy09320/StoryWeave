from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StartStory(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    edition: str = Field(default="", max_length=200)
    wish: str = Field(min_length=1, max_length=4000)
    revision_id: str | None = Field(default=None, min_length=26, max_length=26)
    canon_cutoff: int | None = Field(default=None, ge=0, le=2147483647)
    divergence_at: int | None = Field(default=None, ge=0, le=2147483647)
    request_id: str = Field(min_length=1, max_length=128)


class StoryStart(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    project_id: str
    chapter_id: str
    revision_id: str
    state_version: int
    lookup_pending: bool


class LibraryChoice(BaseModel):
    library_id: str
    title: str
    edition: str
    revision_id: str
    status: str


ImportScope = Literal["project", "library"]


class ImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    scope: ImportScope = "project"
    source_kind: Literal["paste", "txt", "markdown", "personal", "model"] = "paste"
    text: str = Field(min_length=1)
    source_version: str = Field(default="1", min_length=1, max_length=200)
    filename: str | None = Field(default=None, max_length=255)
    revision_id: str | None = None
    title: str | None = None
    edition: str | None = None


class ProposedRule(BaseModel):
    subject_id: str
    field: str
    value: str
    valid_from: int


class EvidenceItem(ProposedRule):
    id: str
    fact_id: str
    name: str
    valid_until: int | None
    knowers: list[str]
    source_id: str
    source_kind: str
    source_version: str
    location: str
    permission: str
    fetched_at: datetime
    paragraph: int
    start: int
    end: int
    quote: str


class ImportPreview(BaseModel):
    import_id: str
    scope: ImportScope
    revision_id: str
    source_kind: str
    state_version: int | None = None
    candidate_revision_id: str | None = None
    evidence: list[EvidenceItem] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    proposed_rules: list[ProposedRule] = Field(default_factory=list)
    unverified: list[str] = Field(default_factory=list)
