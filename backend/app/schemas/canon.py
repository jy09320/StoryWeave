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
