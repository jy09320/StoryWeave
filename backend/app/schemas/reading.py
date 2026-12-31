"""Reading positions use Unicode code point offsets into saved plain text."""

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.project import AIGenerateRequest


class ReadingGenerateRequest(AIGenerateRequest):
    cursor: int | None = Field(default=None, ge=0)
    pov_id: str | None = None


class StoryPoint(BaseModel):
    project_id: str
    chapter_id: str
    cursor: int | None = Field(default=None, ge=0)
    pov_id: str | None = None


class ContextStamp(BaseModel):
    model_config = ConfigDict(frozen=True)

    revision_id: str
    source_epoch: int
    state_version: int
    chapter_revision_id: str
    instruction_ids: tuple[str, ...] = ()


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


class ReadingContext(BaseModel):
    stamp: ContextStamp
    title: str
    edition: str
    point: StoryPoint
    world: dict[str, str] = Field(default_factory=dict)
    dialogue: dict[str, list[str]] = Field(default_factory=dict)
    constraints: list[str] = Field(default_factory=list)
    facts: list[ReadingFact] = Field(default_factory=list)
    fact_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    excluded_reasons: dict[str, str] = Field(default_factory=dict)
    tail: str = ""
    verified: bool = False

    def metadata(self) -> dict:
        return self.model_dump(mode="json", include={
            "stamp", "fact_ids", "evidence_ids", "excluded_reasons", "verified",
        })
