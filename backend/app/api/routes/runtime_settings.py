import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.project import (
    AIRuntimeCapabilityCheckRequest,
    AIRuntimeCapabilityCheckResponse,
    AIRuntimeCapabilityItemResponse,
    AIRuntimeConfigListResponse,
    AIRuntimeConfigResponse,
    AIRuntimeSettingCreate,
    AIRuntimeSettingPatch,
    AIRuntimeSettingResponse,
    AIRuntimeSettingUpdate,
    AIModelListResponse,
    AIModelOptionResponse,
)
from app.services.ai_service import ai_service
from app.services.doctor_service import run_doctor
from app.services.model_cards import (
    get_provider_preset,
    list_all_services,
    list_models_for_service,
    lookup_model,
    validate_model_provider_match,
)
from app.services.runtime_ai_config import mask_api_key, runtime_ai_config_service
from app.services.step_model_router import get_routing_profiles

router = APIRouter()


def _capability_available(summary: str, detail: str | None = None) -> AIRuntimeCapabilityItemResponse:
    return AIRuntimeCapabilityItemResponse(status="available", summary=summary, detail=detail)


def _capability_failed(summary: str, detail: str | None = None) -> AIRuntimeCapabilityItemResponse:
    return AIRuntimeCapabilityItemResponse(status="failed", summary=summary, detail=detail)


def _capability_unsupported(summary: str, detail: str | None = None) -> AIRuntimeCapabilityItemResponse:
    return AIRuntimeCapabilityItemResponse(status="unsupported", summary=summary, detail=detail)


def _config_to_response(config, warnings: list[str] | None = None) -> AIRuntimeConfigResponse:
    return AIRuntimeConfigResponse(
        id=config.id,
        name=config.name,
        provider=config.provider,
        model_id=config.model_id,
        base_url=config.base_url,
        api_key_masked=mask_api_key(config.api_key),
        is_active=config.is_active,
        created_at=config.created_at,
        updated_at=config.updated_at,
        warnings=warnings or [],
    )


def _model_provider_warning(model_id: str | None, provider: str | None) -> list[str]:
    """Return list of warning messages if model doesn't belong to provider."""
    if not model_id or not provider:
        return []
    is_valid, msg = validate_model_provider_match(model_id, provider)
    return [msg] if not is_valid else []


@router.get("/runtime-settings", response_model=AIRuntimeSettingResponse)
async def get_ai_runtime_settings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    config = await runtime_ai_config_service.get_effective_config(db, current_user.id)
    return AIRuntimeSettingResponse(
        provider=str(config["provider"]),
        model_id=str(config["model_id"]),
        base_url=config["base_url"],
        api_key_masked=config["api_key_masked"],
        source=str(config["source"]),
        updated_at=config["updated_at"],
    )


@router.put("/runtime-settings", response_model=AIRuntimeSettingResponse)
async def update_ai_runtime_settings(
    data: AIRuntimeSettingUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    saved = await runtime_ai_config_service.save_active_setting(
        db,
        owner_id=current_user.id,
        provider=data.provider,
        model_id=data.model_id,
        base_url=data.base_url,
        api_key=data.api_key,
    )
    warnings = _model_provider_warning(data.model_id, data.provider)
    return AIRuntimeSettingResponse(
        provider=saved.provider,
        model_id=saved.model_id,
        base_url=saved.base_url,
        api_key_masked=mask_api_key(saved.api_key),
        source="database",
        updated_at=saved.updated_at,
        warnings=warnings,
    )


@router.get("/runtime-settings/configs", response_model=AIRuntimeConfigListResponse)
async def list_ai_runtime_configs(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    configs = await runtime_ai_config_service.list_configs(db, current_user.id)
    return AIRuntimeConfigListResponse(
        configs=[_config_to_response(c) for c in configs],
    )


@router.post("/runtime-settings/configs", response_model=AIRuntimeConfigResponse)
async def create_ai_runtime_config(
    data: AIRuntimeSettingCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    config = await runtime_ai_config_service.create_config(
        db,
        owner_id=current_user.id,
        name=data.name,
        provider=data.provider,
        model_id=data.model_id,
        base_url=data.base_url,
        api_key=data.api_key,
    )
    warnings = _model_provider_warning(data.model_id, data.provider)
    return _config_to_response(config, warnings)


@router.put("/runtime-settings/configs/{config_id}", response_model=AIRuntimeConfigResponse)
async def update_ai_runtime_config(
    config_id: str,
    data: AIRuntimeSettingPatch,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    config = await runtime_ai_config_service.update_config(
        db,
        config_id=config_id,
        owner_id=current_user.id,
        name=data.name,
        provider=data.provider,
        model_id=data.model_id,
        base_url=data.base_url,
        api_key=data.api_key,
    )
    if not config:
        raise HTTPException(status_code=404, detail="Config not found")
    # Use submitted values if provided, otherwise fall back to saved config values
    check_provider = data.provider or config.provider
    check_model_id = data.model_id or config.model_id
    warnings = _model_provider_warning(check_model_id, check_provider)
    return _config_to_response(config, warnings)


@router.delete("/runtime-settings/configs/{config_id}")
async def delete_ai_runtime_config(
    config_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    deleted = await runtime_ai_config_service.delete_config(
        db, config_id=config_id, owner_id=current_user.id,
    )
    if not deleted:
        raise HTTPException(status_code=400, detail="Cannot delete config (not found or is active)")
    return {"ok": True}


@router.post("/runtime-settings/configs/{config_id}/activate", response_model=AIRuntimeConfigResponse)
async def activate_ai_runtime_config(
    config_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    config = await runtime_ai_config_service.set_active(
        db, config_id=config_id, owner_id=current_user.id,
    )
    if not config:
        raise HTTPException(status_code=404, detail="Config not found")
    return _config_to_response(config)


@router.get("/runtime-settings/models", response_model=AIModelListResponse)
async def list_ai_runtime_models(
    config_id: str | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if config_id:
        config_obj = await runtime_ai_config_service.get_config_by_id(db, config_id, current_user.id)
        if not config_obj:
            raise HTTPException(status_code=404, detail="Config not found")
        provider = config_obj.provider
        base_url = config_obj.base_url
        api_key = config_obj.api_key
    else:
        config = await runtime_ai_config_service.get_effective_config(db, current_user.id)
        provider = str(config["provider"] or "openai")
        base_url = config["base_url"]
        api_key = config["api_key"]

    if provider not in ("openai", "openai_compatible"):
        raise HTTPException(status_code=400, detail="Only OpenAI-compatible provider supports automatic model discovery")

    if not api_key:
        raise HTTPException(status_code=400, detail="API key is required to load models")

    try:
        client = AsyncOpenAI(api_key=api_key, base_url=base_url)
        response = await client.models.list()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Load remote models failed: {exc}") from exc

    items = sorted(
        [AIModelOptionResponse(id=model.id, owned_by=getattr(model, "owned_by", None)) for model in response.data],
        key=lambda item: item.id,
    )
    return AIModelListResponse(provider=provider, source="remote", models=items)


@router.get("/runtime-settings/model-cards")
async def list_model_cards(service: str | None = None):
    """List model cards. If service is provided, filter by provider."""
    if service:
        cards = list_models_for_service(service)
    else:
        from app.services.model_cards import MODEL_CARDS
        cards = [c for c in MODEL_CARDS.values() if c.status == "active"]
    return {
        "models": [
            {
                "id": c.id,
                "display_name": c.display_label,
                "provider": c.provider,
                "max_output": c.max_output,
                "context_window": c.context_window,
                "temperature": c.temperature,
                "temperature_range": list(c.temperature_range),
                "capabilities": list(c.capabilities),
                "status": c.status,
            }
            for c in cards
        ]
    }


@router.get("/runtime-settings/model-cards/{model_id}")
async def get_model_card(model_id: str, service: str | None = None):
    """Get a specific model card by ID."""
    card = lookup_model(model_id, service)
    if not card:
        raise HTTPException(status_code=404, detail=f"Model card not found: {model_id}")
    preset = get_provider_preset(card.provider)
    return {
        "id": card.id,
        "display_name": card.display_label,
        "provider": card.provider,
        "max_output": card.max_output,
        "context_window": card.context_window,
        "temperature": card.temperature,
        "temperature_range": list(card.temperature_range),
        "capabilities": list(card.capabilities),
        "status": card.status,
        "provider_preset": {
            "id": preset.id,
            "label": preset.label,
            "base_url": preset.base_url,
            "temperature_range": list(preset.temperature_range),
            "default_temperature": preset.default_temperature,
            "writing_temperature": preset.writing_temperature,
            "temperature_hint": preset.temperature_hint,
        } if preset else None,
    }


@router.get("/runtime-settings/providers")
async def list_providers():
    """List all provider presets with their configurations."""
    presets = list_all_services()
    return {
        "providers": [
            {
                "id": p.id,
                "label": p.label,
                "base_url": p.base_url,
                "api_format": p.api_format,
                "temperature_range": list(p.temperature_range),
                "default_temperature": p.default_temperature,
                "writing_temperature": p.writing_temperature,
                "temperature_hint": p.temperature_hint,
                "requires_api_key": p.requires_api_key,
            }
            for p in presets
        ]
    }


@router.post("/runtime-settings/doctor")
async def run_doctor_diagnostics(
    config_id: str | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Run comprehensive API diagnostics."""
    if config_id:
        config_obj = await runtime_ai_config_service.get_config_by_id(db, config_id, current_user.id)
        if not config_obj:
            raise HTTPException(status_code=404, detail="Config not found")
        provider = config_obj.provider
        model_id = config_obj.model_id
        base_url = config_obj.base_url
        api_key = config_obj.api_key
    else:
        config = await runtime_ai_config_service.get_effective_config(db, current_user.id)
        provider = str(config["provider"] or "openai")
        model_id = str(config["model_id"] or "gpt-4o")
        base_url = config["base_url"]
        api_key = config["api_key"]

    result = await run_doctor(
        provider=provider,
        model_id=model_id,
        base_url=str(base_url) if base_url else None,
        api_key=str(api_key) if api_key else None,
    )
    return result


@router.get("/runtime-settings/routing-profiles")
async def list_routing_profiles():
    """List available per-step routing profiles."""
    return {"profiles": get_routing_profiles()}


@router.post("/runtime-settings/capabilities/check", response_model=AIRuntimeCapabilityCheckResponse)
async def check_ai_runtime_capabilities(
    payload: AIRuntimeCapabilityCheckRequest,
    config_id: str | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    checked_at = datetime.now(timezone.utc)

    try:
        text_probe = await ai_service.generate_runtime_probe_text(
            db,
            owner_id=current_user.id,
            requested_provider=payload.provider,
            requested_model_id=payload.model_id,
            instruction="你是运行时能力探测器。请只返回 OK。",
            text="请返回 OK",
            max_tokens=32,
        )
        text_generation = _capability_available("可用", "基础文本生成请求已成功返回。")
    except Exception as exc:
        detail = str(exc)
        fallback_provider = payload.provider or "openai"
        fallback_model_id = payload.model_id or "gpt-4o"
        return AIRuntimeCapabilityCheckResponse(
            provider=fallback_provider,
            model_id=fallback_model_id,
            checked_at=checked_at,
            text_generation=_capability_failed("失败", detail),
            structured_output=_capability_failed("不可用", "基础文本生成未通过，无法继续验证结构化输出。"),
            tool_calling=_capability_unsupported("不推荐", "当前应用已对三个助手避开 tool calling 依赖，运行时保持保守标记。"),
        )

    provider = str(text_probe["provider"])
    model_id = str(text_probe["model_id"])

    try:
        structured_probe = await ai_service.generate_runtime_probe_text(
            db,
            owner_id=current_user.id,
            requested_provider=provider,
            requested_model_id=model_id,
            instruction=(
                "你是结构化输出探测器。"
                "只返回单行 JSON，对象必须包含 ok、provider、mode 三个字段。"
                "不要输出 Markdown，不要输出解释。"
            ),
            text='返回 JSON：{"ok":true,"provider":"runtime","mode":"structured"}',
            max_tokens=120,
        )
        parsed = json.loads(str(structured_probe["content"]).strip())
        if not isinstance(parsed, dict) or "ok" not in parsed:
            raise ValueError("结构化探测返回了非预期 JSON 结构")
        structured_output = _capability_available("可用", "模型可以稳定返回可解析 JSON，适合当前结构化助手链路。")
    except Exception as exc:
        structured_output = _capability_failed("不稳定", str(exc))

    return AIRuntimeCapabilityCheckResponse(
        provider=provider,
        model_id=model_id,
        checked_at=checked_at,
        text_generation=text_generation,
        structured_output=structured_output,
        tool_calling=_capability_unsupported(
            "不推荐",
            "兼容网关对 tool calling 的字段和流式行为差异较大，当前版本不把它作为三类助手的可用性前提。",
        ),
    )
