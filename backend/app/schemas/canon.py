from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.reading import ReadingMode


class AssetItem(BaseModel):
    path: str
    kind: Literal["profile", "opening", "world"]
    destination: Literal["本篇人物资料", "可选开篇草稿", "本篇条件资料"]
    text: str
    original_length: int
    kept_length: int
    needs_consent: bool
    enabled: bool
    reason: str | None = None
    conflicts: list[str] = Field(default_factory=list)
    keys: list[str] = Field(default_factory=list)
    secondary_keys: list[str] = Field(default_factory=list)
    condition: Literal["none", "and_any", "not_all", "not_any", "and_all"] = "none"
    constant: bool = False


class ParsedAsset(BaseModel):
    spec: Literal["chara_card_v2", "chara_card_v3", "world_info"]
    source: Literal["json", "ccv3", "chara"] = "json"
    fallback_reason: str | None = None
    name: str
    items: list[AssetItem] = Field(default_factory=list)
    ignored: list[str] = Field(default_factory=list)


class AssetPreview(ParsedAsset):
    project_id: str | None
    scope: Literal["project"] = "project"
    revision_id: str | None
    state_version: int
    source_epoch: int
    digest: str


class AssetSelection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    digest: str = Field(pattern="^[a-f0-9]{64}$")
    paths: list[str] = Field(min_length=1, max_length=235)
    accept_truncation: bool = False


class AssetVisibility(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    audience: Literal["manual", "everyone", "named"] = "manual"
    knowers: list[str] = Field(default_factory=list, max_length=32)
    canon_from: int = Field(default=0, ge=0, le=2147483647)
    from_chapter: int = Field(default=1, ge=1, le=2147483647)
    locked: bool = False


class NewAssetStory(BaseModel):
    mode: ReadingMode = "serial"
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200, pattern=r"^[^\x00]+$")
    wish: str = Field(min_length=1, max_length=4000, pattern=r"^[^\x00]+$")


class ApplyAsset(AssetSelection):
    request_id: str = Field(min_length=1, max_length=128, pattern=r"^[^\x00]+$")
    expected_version: int = Field(ge=0)
    story: NewAssetStory | None = None
    visibility: dict[str, AssetVisibility] = Field(default_factory=dict)
    acknowledge_conflicts: bool = False


class AssetReceipt(BaseModel):
    asset_id: str
    project_id: str
    chapter_id: str | None
    project_only: bool
    state_version: int


class StartStory(BaseModel):
    mode: ReadingMode = "serial"
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    edition: str = Field(default="", max_length=200)
    wish: str = Field(min_length=1, max_length=4000)
    project_only: bool = False
    revision_id: str | None = Field(default=None, min_length=26, max_length=26)
    canon_cutoff: int | None = Field(default=None, ge=0, le=2147483647)
    divergence_at: int | None = Field(default=None, ge=0, le=2147483647)
    request_id: str = Field(min_length=1, max_length=128)


class StoryStart(BaseModel):
    mode: ReadingMode = "serial"
    model_config = ConfigDict(from_attributes=True)

    project_id: str
    chapter_id: str
    revision_id: str | None
    project_only: bool = False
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


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision_id: str | None = None
    request_id: str | None = Field(default=None, min_length=1, max_length=128)
    draft: bool = False


class RefreshJobs(BaseModel):
    job_id: str
    draft_job_id: str | None = None


class JobView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    kind: str
    status: str
    attempts: int
    result: dict | None
    error: str | None


class SwitchRevision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision_id: str
    expected_version: int = Field(ge=0)


class VersionOption(BaseModel):
    revision_id: str
    status: Literal["empty", "confirmed"]


class EvidenceReference(BaseModel):
    id: str
    name: str
    location: str
    paragraph: int
    source_version: str


class StoryState(BaseModel):
    mode: ReadingMode = "serial"
    title: str
    edition: str
    versions: list[VersionOption]
    references: list[EvidenceReference]
    project_references: list[EvidenceReference]
    library_id: str | None
    revision_id: str | None
    project_only: bool = False
    openings: list[dict[str, str]] = Field(default_factory=list)
    state_version: int
    source_epoch: int
    lookup_job_id: str | None
    candidate_revision_ids: list[str]


class RevisionDiff(BaseModel):
    revision_id: str
    parent_id: str | None
    status: str
    added: list[EvidenceItem]
    removed: list[EvidenceItem]
    affected_characters: list[str]
    affected_chapter_ids: list[str]
    conflicts: list[str]


class EvidenceView(EvidenceItem):
    title: str
    edition: str
    revision_id: str
    status: str
    paragraph_text: str
