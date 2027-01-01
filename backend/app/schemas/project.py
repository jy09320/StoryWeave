from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationInfo, field_validator

from app.schemas.common import ORMResponseModel

PROJECT_TYPE_VALUES = {"original", "fanfiction", "acg", "tv_movie"}
PROJECT_STATUS_VALUES = {"draft", "active", "paused", "completed"}
PROJECT_CHANNEL_VALUES = {"male", "female", "general"}
CHAPTER_STATUS_VALUES = {"draft", "writing", "review", "done"}
AI_PROVIDER_VALUES = {
    "openai", "anthropic", "openai_compatible",
    "deepseek", "moonshot", "zhipu", "bailian", "minimax",
    "siliconflow", "openrouter", "ollama", "google", "mistral",
    "groq", "together", "fireworks", "baidu", "spark",
    "azure", "ppio", "cohere", "replicate", "cloudflare", "xai",
}


def normalize_optional_text(value: str | None) -> str | None:
    if value is None:
        return None

    stripped = value.strip()
    return stripped or None


def normalize_string_list(value: list[str] | None) -> list[str]:
    if not value:
        return []

    normalized: list[str] = []
    seen: set[str] = set()

    for item in value:
        stripped = item.strip()
        if not stripped or stripped in seen:
            continue
        normalized.append(stripped)
        seen.add(stripped)

    return normalized


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    type: str = Field(default="original")
    source_work: str | None = Field(default=None, max_length=200)
    channel: str | None = Field(default=None, max_length=20)
    genres: list[str] = Field(default_factory=list, max_length=10)
    tropes: list[str] = Field(default_factory=list, max_length=20)
    premise: str | None = Field(default=None, max_length=4000)
    default_model_provider: str | None = Field(default=None, max_length=50)
    default_model_id: str | None = Field(default=None, max_length=100)
    ai_draft: ProjectDraftSnapshot | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Project title cannot be empty")
        return stripped

    @field_validator("description", "source_work", "premise", "default_model_provider", "default_model_id", mode="before")
    @classmethod
    def normalize_optional_fields(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)

    @field_validator("type")
    @classmethod
    def validate_type(cls, value: str) -> str:
        if value not in PROJECT_TYPE_VALUES:
            raise ValueError("Invalid project type")
        return value

    @field_validator("channel")
    @classmethod
    def validate_channel(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in PROJECT_CHANNEL_VALUES:
            raise ValueError("Invalid project channel")
        return value

    @field_validator("genres", "tropes", mode="before")
    @classmethod
    def normalize_list_fields(cls, value: list[str] | None) -> list[str]:
        return normalize_string_list(value)


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    type: str | None = None
    source_work: str | None = Field(default=None, max_length=200)
    status: str | None = None
    channel: str | None = Field(default=None, max_length=20)
    genres: list[str] | None = Field(default=None, max_length=10)
    tropes: list[str] | None = Field(default=None, max_length=20)
    premise: str | None = Field(default=None, max_length=4000)
    default_model_provider: str | None = Field(default=None, max_length=50)
    default_model_id: str | None = Field(default=None, max_length=100)

    @field_validator("title")
    @classmethod
    def validate_optional_title(cls, value: str | None) -> str | None:
        if value is None:
            return None

        stripped = value.strip()
        if not stripped:
            raise ValueError("Project title cannot be empty")
        return stripped

    @field_validator("description", "source_work", "premise", "default_model_provider", "default_model_id", mode="before")
    @classmethod
    def normalize_optional_update_fields(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)

    @field_validator("type")
    @classmethod
    def validate_optional_type(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in PROJECT_TYPE_VALUES:
            raise ValueError("Invalid project type")
        return value

    @field_validator("status")
    @classmethod
    def validate_project_status(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in PROJECT_STATUS_VALUES:
            raise ValueError("Invalid project status")
        return value

    @field_validator("channel")
    @classmethod
    def validate_optional_channel(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in PROJECT_CHANNEL_VALUES:
            raise ValueError("Invalid project channel")
        return value

    @field_validator("genres", "tropes", mode="before")
    @classmethod
    def normalize_optional_list_fields(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return normalize_string_list(value)


class ProjectDraftRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    type: str = Field(default="original")
    source_work: str | None = Field(default=None, max_length=200)
    channel: str | None = Field(default=None, max_length=20)
    genres: list[str] = Field(default_factory=list, max_length=10)
    tropes: list[str] = Field(default_factory=list, max_length=20)
    premise: str | None = Field(default=None, max_length=4000)
    model_provider: str | None = Field(default=None, max_length=50)
    model_id: str | None = Field(default=None, max_length=100)

    @field_validator("title")
    @classmethod
    def validate_draft_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Project title cannot be empty")
        return stripped

    @field_validator("description", "source_work", "premise", "model_provider", "model_id", mode="before")
    @classmethod
    def normalize_draft_optional_fields(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)

    @field_validator("type")
    @classmethod
    def validate_draft_type(cls, value: str) -> str:
        if value not in PROJECT_TYPE_VALUES:
            raise ValueError("Invalid project type")
        return value

    @field_validator("channel")
    @classmethod
    def validate_draft_channel(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in PROJECT_CHANNEL_VALUES:
            raise ValueError("Invalid project channel")
        return value

    @field_validator("genres", "tropes", mode="before")
    @classmethod
    def normalize_draft_list_fields(cls, value: list[str] | None) -> list[str]:
        return normalize_string_list(value)


class ProjectDraftResponse(BaseModel):
    summary: str
    world_setting_title: str
    world_setting_overview: str
    world_setting_rules: str | None = None
    world_setting_factions: str | None = None
    world_setting_locations: str | None = None
    world_setting_timeline: str | None = None
    opening_chapters: list[str] = Field(default_factory=list)
    outline_chapters: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class ProjectDraftSnapshot(BaseModel):
    summary: str = Field(min_length=1, max_length=2000)
    world_setting_title: str = Field(min_length=1, max_length=200)
    world_setting_overview: str = Field(min_length=1, max_length=4000)
    world_setting_rules: str | None = Field(default=None, max_length=4000)
    world_setting_factions: str | None = Field(default=None, max_length=4000)
    world_setting_locations: str | None = Field(default=None, max_length=4000)
    world_setting_timeline: str | None = Field(default=None, max_length=4000)
    opening_chapters: list[str] = Field(default_factory=list, max_length=10)
    outline_chapters: list[str] = Field(default_factory=list, max_length=20)
    notes: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("summary", "world_setting_title", "world_setting_overview")
    @classmethod
    def validate_required_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Draft field cannot be empty")
        return stripped

    @field_validator("opening_chapters", "outline_chapters", "notes", mode="before")
    @classmethod
    def normalize_snapshot_list_fields(cls, value: list[str] | None) -> list[str]:
        return normalize_string_list(value)

    @field_validator(
        "world_setting_rules",
        "world_setting_factions",
        "world_setting_locations",
        "world_setting_timeline",
        mode="before",
    )
    @classmethod
    def normalize_snapshot_optional_fields(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)


class ChapterCreate(BaseModel):
    expected_version: int | None = None
    project_id: str = Field(min_length=26, max_length=26)
    title: str = Field(min_length=1, max_length=200)
    order_index: int = Field(default=0, ge=0)
    content: str | None = None
    plain_text: str | None = None
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("title")
    @classmethod
    def validate_chapter_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Chapter title cannot be empty")
        return stripped

    @field_validator("content", "plain_text", "notes", mode="before")
    @classmethod
    def normalize_chapter_optional_fields(cls, value: str | None, info: ValidationInfo) -> str | None:
        if info.data.get("expected_version") is not None and info.field_name in {"content", "plain_text"}:
            return value
        return normalize_optional_text(value)


class ChapterUpdate(BaseModel):
    expected_version: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    order_index: int | None = Field(default=None, ge=0)
    content: str | None = None
    plain_text: str | None = None
    summary: str | None = Field(default=None, max_length=4000)
    word_count: int | None = Field(default=None, ge=0)
    status: str | None = None
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("title")
    @classmethod
    def validate_optional_chapter_title(cls, value: str | None) -> str | None:
        if value is None:
            return None

        stripped = value.strip()
        if not stripped:
            raise ValueError("Chapter title cannot be empty")
        return stripped

    @field_validator("content", "plain_text", "summary", "notes", mode="before")
    @classmethod
    def normalize_chapter_update_fields(cls, value: str | None, info: ValidationInfo) -> str | None:
        if info.data.get("expected_version") is not None and info.field_name in {"content", "plain_text"}:
            return value
        return normalize_optional_text(value)

    @field_validator("status")
    @classmethod
    def validate_chapter_status(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in CHAPTER_STATUS_VALUES:
            raise ValueError("Invalid chapter status")
        return value


class ChapterReorderItem(BaseModel):
    id: str = Field(min_length=26, max_length=26)
    order_index: int = Field(ge=1)


class CharacterCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    alias: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    profile: str | None = Field(default=None, max_length=4000)
    personality: str | None = Field(default=None, max_length=4000)
    background: str | None = Field(default=None, max_length=4000)
    relationship_notes: str | None = Field(default=None, max_length=4000)
    tags: str | None = Field(default=None, max_length=500)

    @field_validator("name")
    @classmethod
    def validate_character_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Character name cannot be empty")
        return stripped

    @field_validator(
        "alias",
        "description",
        "profile",
        "personality",
        "background",
        "relationship_notes",
        "tags",
        mode="before",
    )
    @classmethod
    def normalize_character_optional_fields(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)


class CharacterUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    alias: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    profile: str | None = Field(default=None, max_length=4000)
    personality: str | None = Field(default=None, max_length=4000)
    background: str | None = Field(default=None, max_length=4000)
    relationship_notes: str | None = Field(default=None, max_length=4000)
    tags: str | None = Field(default=None, max_length=500)

    @field_validator("name")
    @classmethod
    def validate_optional_character_name(cls, value: str | None) -> str | None:
        if value is None:
            return None

        stripped = value.strip()
        if not stripped:
            raise ValueError("Character name cannot be empty")
        return stripped

    @field_validator(
        "alias",
        "description",
        "profile",
        "personality",
        "background",
        "relationship_notes",
        "tags",
        mode="before",
    )
    @classmethod
    def normalize_character_update_fields(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)


class ProjectCharacterCreate(BaseModel):
    character_id: str = Field(min_length=26, max_length=26)
    role_label: str | None = Field(default=None, max_length=100)
    summary: str | None = Field(default=None, max_length=2000)
    sort_order: int = Field(default=0, ge=0)

    @field_validator("role_label", "summary", mode="before")
    @classmethod
    def normalize_project_character_fields(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)


class ProjectCharacterUpdate(BaseModel):
    role_label: str | None = Field(default=None, max_length=100)
    summary: str | None = Field(default=None, max_length=2000)
    sort_order: int | None = Field(default=None, ge=0)

    @field_validator("role_label", "summary", mode="before")
    @classmethod
    def normalize_project_character_update_fields(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)


class WorldSettingUpsert(BaseModel):
    title: str = Field(default="世界观设定", min_length=1, max_length=200)
    overview: str | None = Field(default=None, max_length=8000)
    rules: str | None = Field(default=None, max_length=8000)
    factions: str | None = Field(default=None, max_length=8000)
    locations: str | None = Field(default=None, max_length=8000)
    timeline: str | None = Field(default=None, max_length=8000)
    extra_notes: str | None = Field(default=None, max_length=8000)

    @field_validator("title")
    @classmethod
    def validate_world_setting_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("World setting title cannot be empty")
        return stripped

    @field_validator("overview", "rules", "factions", "locations", "timeline", "extra_notes", mode="before")
    @classmethod
    def normalize_world_setting_fields(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)


class ProjectImportCharacterDraft(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    alias: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    profile: str | None = Field(default=None, max_length=4000)
    personality: str | None = Field(default=None, max_length=4000)
    background: str | None = Field(default=None, max_length=4000)
    relationship_notes: str | None = Field(default=None, max_length=4000)
    tags: str | None = Field(default=None, max_length=500)
    role_label: str | None = Field(default=None, max_length=100)
    project_summary: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def validate_import_character_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Character name cannot be empty")
        return stripped

    @field_validator(
        "alias",
        "description",
        "profile",
        "personality",
        "background",
        "relationship_notes",
        "tags",
        "role_label",
        "project_summary",
        mode="before",
    )
    @classmethod
    def normalize_import_character_fields(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)


class ProjectImportWorldSettingDraft(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    overview: str | None = Field(default=None, max_length=8000)
    rules: str | None = Field(default=None, max_length=8000)
    factions: str | None = Field(default=None, max_length=8000)
    locations: str | None = Field(default=None, max_length=8000)
    timeline: str | None = Field(default=None, max_length=8000)
    extra_notes: str | None = Field(default=None, max_length=8000)

    @field_validator("title", mode="before")
    @classmethod
    def normalize_import_world_title(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)

    @field_validator("overview", "rules", "factions", "locations", "timeline", "extra_notes", mode="before")
    @classmethod
    def normalize_import_world_fields(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)


class ProjectImportAnalysisResult(BaseModel):
    characters: list[ProjectImportCharacterDraft] = Field(default_factory=list)
    world_setting: ProjectImportWorldSettingDraft | None = None
    notes: list[str] = Field(default_factory=list)


class ProjectWorldAutoCompleteRequest(BaseModel):
    mode: str = Field(default="hybrid", max_length=20)
    source_text: str | None = Field(default=None, max_length=30000)
    command: str | None = Field(default=None, max_length=4000)
    guidance: str | None = Field(default=None, max_length=2000)
    model_provider: str | None = Field(default=None, max_length=50)
    model_id: str | None = Field(default=None, max_length=100)

    @field_validator("mode")
    @classmethod
    def validate_world_autocomplete_mode(cls, value: str) -> str:
        if value not in {"import", "command", "hybrid"}:
            raise ValueError("Invalid world autocomplete mode")
        return value

    @field_validator("source_text", "command", "guidance", "model_provider", "model_id", mode="before")
    @classmethod
    def normalize_world_autocomplete_fields(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)


class ProjectImportRequest(BaseModel):
    source_text: str = Field(min_length=1, max_length=30000)
    guidance: str | None = Field(default=None, max_length=2000)
    model_provider: str | None = Field(default=None, max_length=50)
    model_id: str | None = Field(default=None, max_length=100)

    @field_validator("source_text")
    @classmethod
    def validate_import_source_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Import source text cannot be empty")
        return stripped

    @field_validator("guidance", "model_provider", "model_id", mode="before")
    @classmethod
    def normalize_import_request_fields(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)


class ChapterResponse(ORMResponseModel):
    state_version: int | None = None
    revision_id: str | None = None
    id: str
    project_id: str
    title: str
    order_index: int
    content: str | None
    plain_text: str | None
    summary: str | None
    word_count: int
    status: str
    notes: str | None
    created_at: datetime
    updated_at: datetime


class ChapterVersionResponse(ORMResponseModel):
    id: str
    chapter_id: str
    content: str
    plain_text: str | None
    word_count: int | None
    change_note: str | None
    created_at: datetime


class ChapterMemoryResponse(ORMResponseModel):
    state_version: int | None = None
    id: str
    chapter_id: str
    summary_short: str | None
    summary_long: str | None
    key_events: list[dict]
    character_state_changes: list[dict]
    relationship_changes: list[dict]
    open_loops: list[dict]
    resolved_loops: list[dict]
    timeline_markers: list[dict]
    important_objects: list[dict]
    knowledge_state_changes: list[dict]
    updated_at: datetime


class ChapterMemoryUpdate(BaseModel):
    expected_version: int | None = None
    summary_short: str | None = None
    summary_long: str | None = None
    key_events: list[dict] | None = None
    character_state_changes: list[dict] | None = None
    relationship_changes: list[dict] | None = None
    open_loops: list[dict] | None = None
    resolved_loops: list[dict] | None = None
    timeline_markers: list[dict] | None = None
    important_objects: list[dict] | None = None
    knowledge_state_changes: list[dict] | None = None


class CharacterResponse(ORMResponseModel):
    id: str
    name: str
    alias: str | None
    description: str | None
    profile: str | None
    personality: str | None
    background: str | None
    relationship_notes: str | None
    tags: str | None
    portrait_url: str | None = None
    created_at: datetime
    updated_at: datetime


class ProjectCharacterResponse(ORMResponseModel):
    id: str
    project_id: str
    character_id: str
    role_label: str | None
    summary: str | None
    sort_order: int
    created_at: datetime
    updated_at: datetime
    character: CharacterResponse


class WorldSettingResponse(ORMResponseModel):
    id: str
    project_id: str
    title: str
    overview: str | None
    rules: str | None
    factions: str | None
    locations: str | None
    timeline: str | None
    extra_notes: str | None
    created_at: datetime
    updated_at: datetime


class ProjectImportResponse(BaseModel):
    created_character_count: int
    updated_character_count: int
    linked_character_count: int
    imported_character_count: int
    world_setting_updated: bool
    notes: list[str] = Field(default_factory=list)
    characters: list[ProjectCharacterResponse] = Field(default_factory=list)
    world_setting: WorldSettingResponse | None = None


class ProjectWorldAutoCompleteResponse(BaseModel):
    world_setting: WorldSettingResponse
    notes: list[str] = Field(default_factory=list)
    applied_sources: list[str] = Field(default_factory=list)
    world_setting_updated: bool = False


class ProjectResponse(ORMResponseModel):
    id: str
    title: str
    description: str | None
    type: str
    source_work: str | None
    status: str
    channel: str | None
    genres: list[str] = Field(default_factory=list)
    tropes: list[str] = Field(default_factory=list)
    premise: str | None
    default_model_provider: str | None
    default_model_id: str | None
    created_at: datetime
    updated_at: datetime

class ProjectDetailResponse(ProjectResponse):
    state_version: int | None = None
    chapters: list[ChapterResponse]
    project_characters: list[ProjectCharacterResponse] = []
    world_setting: WorldSettingResponse | None = None


class AIRuntimeSettingUpdate(BaseModel):
    clear_api_key: bool = False
    provider: str = Field(default="openai", max_length=50)
    model_id: str = Field(min_length=1, max_length=100)
    base_url: str | None = Field(default=None, max_length=500)
    api_key: str | None = None

    @field_validator("provider")
    @classmethod
    def validate_provider(cls, value: str) -> str:
        stripped = value.strip()
        if stripped not in AI_PROVIDER_VALUES:
            raise ValueError("Invalid AI provider")
        return stripped

    @field_validator("model_id")
    @classmethod
    def validate_model_id(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Model id cannot be empty")
        return stripped

    @field_validator("base_url", "api_key", mode="before")
    @classmethod
    def normalize_runtime_setting_fields(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)


class AIRuntimeSettingCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    provider: str = Field(default="openai", max_length=50)
    model_id: str = Field(min_length=1, max_length=100)
    base_url: str | None = Field(default=None, max_length=500)
    api_key: str | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Config name cannot be empty")
        return stripped

    @field_validator("provider")
    @classmethod
    def validate_provider(cls, value: str) -> str:
        stripped = value.strip()
        if stripped not in AI_PROVIDER_VALUES:
            raise ValueError("Invalid AI provider")
        return stripped

    @field_validator("model_id")
    @classmethod
    def validate_model_id(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Model id cannot be empty")
        return stripped

    @field_validator("base_url", "api_key", mode="before")
    @classmethod
    def normalize_create_fields(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)


class AIRuntimeSettingPatch(BaseModel):
    clear_api_key: bool = False
    name: str | None = Field(default=None, max_length=100)
    provider: str | None = Field(default=None, max_length=50)
    model_id: str | None = Field(default=None, max_length=100)
    base_url: str | None = Field(default=None, max_length=500)
    api_key: str | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Config name cannot be empty")
        return stripped

    @field_validator("provider")
    @classmethod
    def validate_provider(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if stripped not in AI_PROVIDER_VALUES:
            raise ValueError("Invalid AI provider")
        return stripped

    @field_validator("model_id")
    @classmethod
    def validate_model_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Model id cannot be empty")
        return stripped

    @field_validator("base_url", "api_key", mode="before")
    @classmethod
    def normalize_patch_fields(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)


class AIRuntimeConfigResponse(ORMResponseModel):
    id: str
    name: str
    provider: str
    model_id: str
    base_url: str | None
    api_key_masked: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    warnings: list[str] = Field(default_factory=list)


class AIRuntimeSettingResponse(ORMResponseModel):
    provider: str
    model_id: str
    base_url: str | None
    api_key_masked: str | None
    source: str
    updated_at: datetime | None = None
    warnings: list[str] = Field(default_factory=list)


class AIRuntimeConfigListResponse(BaseModel):
    configs: list[AIRuntimeConfigResponse]


class AIModelOptionResponse(BaseModel):
    id: str
    owned_by: str | None = None


class AIModelListResponse(BaseModel):
    provider: str
    source: str
    models: list[AIModelOptionResponse]


class AIRuntimeCapabilityCheckRequest(BaseModel):
    provider: str | None = Field(default=None, max_length=50)
    model_id: str | None = Field(default=None, max_length=100)

    @field_validator("provider", "model_id", mode="before")
    @classmethod
    def normalize_runtime_capability_check_fields(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)


class AIRuntimeCapabilityItemResponse(BaseModel):
    status: str
    summary: str
    detail: str | None = None


class AIRuntimeCapabilityCheckResponse(ORMResponseModel):
    provider: str
    model_id: str
    checked_at: datetime
    text_generation: AIRuntimeCapabilityItemResponse
    structured_output: AIRuntimeCapabilityItemResponse
    tool_calling: AIRuntimeCapabilityItemResponse


class AIGenerateRequest(BaseModel):
    project_id: str
    chapter_id: str | None = None
    text: str
    instruction: str = "请续写以下内容，保持风格一致"
    model_provider: str | None = None
    model_id: str | None = None
    temperature: float = 0.8
    max_tokens: int = 2000
    revision_mode: str | None = None  # auto|polish|rewrite|rework|anti-detect|spot-fix


class AIContextPreviewSectionResponse(BaseModel):
    title: str
    content: str


class AIContextPreviewResponse(BaseModel):
    intent: str
    sections: list[AIContextPreviewSectionResponse] = Field(default_factory=list)
    final_instruction: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class AIRetrievalPreviewChunkResponse(BaseModel):
    chunk_id: str
    chapter_id: str
    chapter_order: int
    chunk_index: int
    scene_label: str | None = None
    content: str
    content_short: str | None = None
    characters: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    start_offset: int | None = None
    end_offset: int | None = None
    score: float
    matched_terms: list[str] = Field(default_factory=list)
    match_reasons: list[str] = Field(default_factory=list)


class AIRetrievalPreviewResponse(BaseModel):
    query_terms: list[str] = Field(default_factory=list)
    chunks: list[AIRetrievalPreviewChunkResponse] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AIContinuationGenerateResponse(BaseModel):
    final_content: str
    continuity_report: dict[str, Any] = Field(default_factory=dict)
    aigc_detection: dict[str, Any] | None = None
    revision_applied: bool = False
    revision_info: dict[str, Any] | None = None
    warnings: list[str] = Field(default_factory=list)
    fallbacks: list[str] = Field(default_factory=list)
    trace: list[dict[str, Any]] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AIContinuationDebugResponse(AIContinuationGenerateResponse):
    plan: dict[str, Any] = Field(default_factory=dict)
    context_bundle: dict[str, Any] = Field(default_factory=dict)
    draft: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Story QA models
# ---------------------------------------------------------------------------


class StoryQARequest(BaseModel):
    project_id: str
    question: str
    model_provider: str | None = None
    model_id: str | None = None


class StoryQASourceRef(BaseModel):
    type: str
    label: str
    chapter_order: int | None = None
    excerpt: str | None = None


class StoryQAResponse(BaseModel):
    answer: str
    sources: list[StoryQASourceRef] = Field(default_factory=list)
    query_terms: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Story Graph response models
# ---------------------------------------------------------------------------


class StoryEntityResponse(ORMResponseModel):
    id: str
    project_id: str
    entity_type: str
    canonical_name: str
    aliases: list[str] = Field(default_factory=list)
    description: str | None = None
    tags: list[str] = Field(default_factory=list)
    first_seen_chapter_order: int = 0
    last_seen_chapter_order: int = 0
    mention_count: int = 0


class StoryEventResponse(ORMResponseModel):
    id: str
    project_id: str
    chapter_order: int = 0
    title: str
    summary: str | None = None
    event_type: str = "scene"
    location: str | None = None
    participants: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class StoryRelationResponse(ORMResponseModel):
    id: str
    project_id: str
    source_entity_name: str
    target_entity_name: str
    relation_type: str
    status_after: str | None = None
    chapter_order: int = 0


class StoryOpenLoopResponse(ORMResponseModel):
    id: str
    project_id: str
    label: str
    description: str | None = None
    priority: str = "medium"
    status: str = "open"
    related_entities: list[str] = Field(default_factory=list)
    first_seen_chapter_order: int = 0
    last_seen_chapter_order: int = 0
    mention_count: int = 0


class StoryGraphResponse(BaseModel):
    entities: list[StoryEntityResponse] = Field(default_factory=list)
    events: list[StoryEventResponse] = Field(default_factory=list)
    relations: list[StoryRelationResponse] = Field(default_factory=list)
    open_loops: list[StoryOpenLoopResponse] = Field(default_factory=list)


class StoryEntityListResponse(BaseModel):
    items: list[StoryEntityResponse] = Field(default_factory=list)
    total: int = 0


# ---------------------------------------------------------------------------
# Character Chat Session models
# ---------------------------------------------------------------------------


class CharacterChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    created_at: str


class CharacterChatSessionCreate(BaseModel):
    project_id: str | None = None
    title: str | None = Field(default=None, max_length=200)
    model_id: str | None = Field(default=None, max_length=100)


class CharacterChatRequest(BaseModel):
    message: str = Field(max_length=8000)
    project_id: str | None = None
    model_id: str | None = Field(default=None, max_length=100)


class CharacterChatSessionResponse(ORMResponseModel):
    id: str
    character_id: str
    project_id: str | None
    title: str
    messages: list[CharacterChatMessage] = Field(default_factory=list)
    model_id: str | None
    created_at: datetime
    updated_at: datetime
