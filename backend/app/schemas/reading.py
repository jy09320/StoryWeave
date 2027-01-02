"""Reading positions use Unicode code point offsets into saved plain text."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.project import AIGenerateRequest

ReadingMode = Literal["serial", "short"]


class ReadingGenerateRequest(AIGenerateRequest):
    cursor: int | None = Field(default=None, ge=0)
    pov_id: str | None = None


class StoryPoint(BaseModel):
    opening_id: str | None = Field(default=None, min_length=26, max_length=26)
    project_id: str
    chapter_id: str
    cursor: int | None = Field(default=None, ge=0)
    pov_id: str | None = None


class ContextStamp(BaseModel):
    model_config = ConfigDict(frozen=True)

    revision_id: str | None
    source_epoch: int
    state_version: int
    chapter_revision_id: str
    instruction_ids: tuple[str, ...] = ()


class StartRun(StoryPoint):
    model_config = ConfigDict(extra="forbid")
    mode: ReadingMode = "serial"
    request_id: str = Field(min_length=1, max_length=128)


class ReaderEvent(BaseModel):
    seq: int
    kind: Literal["progress", "segment", "unverified", "blocked", "done", "cancelled"]
    text: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    review_status: Literal["pending", "checked", "unverified", "blocked", "cancelled"] = "pending"
    reason: Literal["conflict", "interrupted", "configuration", "credentials", "quota",
                    "model", "throttled", "connection", "incomplete"] | None = None


class ReviewPosition(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    draft_version: int = Field(ge=0)
    visible_seq: int = Field(ge=0)


class DraftUpdate(ReviewPosition):
    text: str = Field(pattern=r"^[^\x00]*$")


class DraftView(DraftUpdate):
    draft_id: str


class NextInstruction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(min_length=1, max_length=1000, pattern=r"^[^\x00]+$")
    scope: Literal["next_chapter"]
    expected_version: int = Field(ge=0)
    resolution: Literal["from_now", "edit_history"] | None = None


class ReaderAction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["save", "continue", "redirect", "reject", "undo"]
    request_id: str = Field(min_length=1, max_length=128, pattern=r"^[^\x00]+$")
    stamp: ContextStamp
    draft_version: int = Field(ge=0)
    visible_seq: int = Field(ge=0)
    cut_codepoints: int | None = Field(default=None, gt=0)
    confirm_prefix: bool = False
    confirm_unverified: bool = False
    instruction: str | None = Field(default=None, min_length=1, max_length=1000, pattern=r"^[^\x00]+$")
    resolution: Literal["from_now", "edit_history"] | None = None


class ActionResult(BaseModel):
    kind: str
    stamp: ContextStamp
    revision_id: str | None = None
    draft_id: str | None = None
    next_run_id: str | None = None
    next_chapter_id: str | None = None
    created_chapter: bool = False
    instruction_id: str | None = None
    resolved_instruction_ids: list[str] = Field(default_factory=list)
    consumed: int = 0


class RunView(BaseModel):
    mode: ReadingMode = "serial"
    run_id: str
    status: str
    project_id: str
    chapter_id: str
    stamp: ContextStamp
    last_seq: int
    events: list[ReaderEvent]
    draft: DraftView | None = None
    action: ActionResult | None = None


class ReadingFact(BaseModel):
    id: str
    subject_id: str
    name: str
    field: str
    value: str
    knowers: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    supporting_fact_ids: list[str] = Field(default_factory=list)
    locked: bool = False

    @property
    def fact_ids(self) -> list[str]:
        return [self.id, *self.supporting_fact_ids]


class ReadingAsset(BaseModel):
    id: str
    source: str
    path: str
    name: str
    text: str
    locked: bool
    trigger: str


class ReadingContext(BaseModel):
    mode: ReadingMode = "serial"
    assets: list[ReadingAsset] = Field(default_factory=list)
    opening: str | None = None
    stamp: ContextStamp
    title: str
    edition: str
    point: StoryPoint
    world: dict[str, str] = Field(default_factory=dict)
    dialogue: dict[str, list[str]] = Field(default_factory=dict)
    constraints: list[str] = Field(default_factory=list)
    instructions: list[str] = Field(default_factory=list)
    facts: list[ReadingFact] = Field(default_factory=list)
    fact_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    excluded_reasons: dict[str, str] = Field(default_factory=dict)
    tail: str = ""
    verified: bool = False

    def metadata(self) -> dict:
        result = self.model_dump(mode="json", include={
            "stamp", "fact_ids", "evidence_ids", "excluded_reasons", "verified",
        })
        if self.assets:
            result["asset_hits"] = [item.model_dump(include={"id", "source", "path", "trigger"}) for item in self.assets]
        return result
