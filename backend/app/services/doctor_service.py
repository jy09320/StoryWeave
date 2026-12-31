"""Doctor service — API connectivity and model availability diagnostics.

Ported from InkOS packages/cli/src/commands/doctor.ts

Provides comprehensive health checks:
1. API key validation
2. Base URL connectivity
3. Model discovery (/models endpoint)
4. Inference probe (send "Say OK" with maxTokens=16)
5. Temperature/model compatibility check
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from openai import AsyncOpenAI

from app.services.model_cards import (
    clamp_temperature,
    get_provider_preset,
    guess_service_from_base_url,
    lookup_model,
)
from app.services.llm_error_wrapper import wrap_llm_error

logger = logging.getLogger(__name__)


async def run_doctor(
    *,
    provider: str | None = None,
    model_id: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
) -> dict[str, Any]:
    """Run comprehensive diagnostics on the LLM configuration.

    Returns a structured report with checks and recommendations.
    """
    report: dict[str, Any] = {
        "checks": [],
        "overall": "ok",  # ok, warning, error
        "recommendations": [],
    }

    # Step 1: Validate inputs
    if not api_key:
        report["checks"].append({
            "name": "API Key",
            "status": "error",
            "message": "未配置 API Key",
            "detail": "请在设置中心保存 API Key",
        })
        report["overall"] = "error"
        return report

    report["checks"].append({
        "name": "API Key",
        "status": "ok",
        "message": f"已配置（{api_key[:4]}***{api_key[-4:] if len(api_key) > 8 else '***'}）",
    })

    # Step 2: Guess service from base_url
    guessed_service = guess_service_from_base_url(base_url)
    service = provider or guessed_service or "custom"
    preset = get_provider_preset(service)

    if preset:
        report["checks"].append({
            "name": "Provider 识别",
            "status": "ok",
            "message": f"识别为 {preset.label}（{preset.base_url}）",
        })
    else:
        report["checks"].append({
            "name": "Provider 识别",
            "status": "warning",
            "message": f"未识别 provider（base_url={base_url}），将使用 OpenAI 兼容协议",
        })

    # Step 3: Probe /models endpoint
    effective_url = base_url or (preset.base_url if preset else "https://api.openai.com/v1")
    models_result = await _probe_models(effective_url, api_key)

    if models_result["success"]:
        model_count = models_result["count"]
        report["checks"].append({
            "name": "模型列表",
            "status": "ok",
            "message": f"发现 {model_count} 个可用模型",
            "detail": models_result.get("sample_models", []),
        })
    else:
        report["checks"].append({
            "name": "模型列表",
            "status": "warning",
            "message": f"无法获取模型列表：{models_result['error']}",
        })

    # Step 4: Model card lookup
    if model_id:
        card = lookup_model(model_id, service)
        if card:
            report["checks"].append({
                "name": "Model Card",
                "status": "ok",
                "message": f"{card.display_label} — 输出上限 {card.max_output}, 上下文 {card.context_window}",
                "detail": {
                    "max_output": card.max_output,
                    "context_window": card.context_window,
                    "temperature": card.temperature,
                    "temperature_range": list(card.temperature_range),
                    "capabilities": list(card.capabilities),
                },
            })

            # Check temperature compatibility
            if card.temperature is not None:
                report["recommendations"].append(
                    f"模型 {card.id} 要求 temperature={card.temperature}（服务器硬约束），已自动钳制"
                )
        else:
            report["checks"].append({
                "name": "Model Card",
                "status": "warning",
                "message": f"未找到模型 {model_id} 的卡片信息，将使用默认配置",
            })

    # Step 5: Inference probe
    effective_model = model_id or "gpt-4o"
    if models_result["success"] and models_result.get("sample_models"):
        # Try to find a known model in the available list
        available = [m.lower() for m in models_result["sample_models"]]
        for candidate in [effective_model, "gpt-4o", "deepseek-chat", "claude-3-5-sonnet"]:
            if candidate.lower() in available:
                effective_model = candidate
                break

    # Apply temperature clamping for the probe
    probe_temp, _ = clamp_temperature(service, effective_model, 0.7)

    inference_result = await _probe_inference(
        effective_url, api_key, effective_model, probe_temp,
    )

    if inference_result["success"]:
        report["checks"].append({
            "name": "推理测试",
            "status": "ok",
            "message": f"模型 {effective_model} 推理成功（{inference_result['latency_ms']}ms）",
            "detail": {
                "model": effective_model,
                "response": inference_result.get("response", ""),
                "latency_ms": inference_result["latency_ms"],
                "temperature_used": probe_temp,
            },
        })
    else:
        report["checks"].append({
            "name": "推理测试",
            "status": "error",
            "message": f"推理失败：{inference_result['error']}",
        })
        report["overall"] = "error"

    # Step 6: Temperature compatibility check
    if preset and model_id:
        temp_range = preset.temperature_range
        card = lookup_model(model_id, service)
        if card and card.temperature is not None:
            report["checks"].append({
                "name": "Temperature 兼容性",
                "status": "info",
                "message": f"模型 {model_id} 要求固定 temperature={card.temperature}，已自动钳制",
            })
        else:
            report["checks"].append({
                "name": "Temperature 兼容性",
                "status": "ok",
                "message": f"允许范围 [{temp_range[0]}, {temp_range[1]}]",
            })

    # Finalize
    error_count = sum(1 for c in report["checks"] if c["status"] == "error")
    warning_count = sum(1 for c in report["checks"] if c["status"] == "warning")

    if error_count > 0:
        report["overall"] = "error"
    elif warning_count > 0:
        report["overall"] = "warning"

    return report


async def _probe_models(base_url: str, api_key: str) -> dict[str, Any]:
    """Probe the /models endpoint."""
    try:
        client = AsyncOpenAI(api_key=api_key, base_url=base_url)
        response = await asyncio.wait_for(client.models.list(), timeout=10)
        models = [m.id for m in response.data]
        return {
            "success": True,
            "count": len(models),
            "sample_models": sorted(models)[:10],
        }
    except asyncio.TimeoutError:
        return {"success": False, "error": "连接超时（10秒）"}
    except Exception as exc:
        return {"success": False, "error": str(exc)[:200]}


async def _probe_inference(
    base_url: str,
    api_key: str,
    model: str,
    temperature: float,
) -> dict[str, Any]:
    """Send a minimal inference probe."""
    try:
        client = AsyncOpenAI(api_key=api_key, base_url=base_url)
        start = time.monotonic()
        response = await asyncio.wait_for(
            client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": "Say OK"}],
                max_tokens=16,
                temperature=temperature,
            ),
            timeout=30,
        )
        latency_ms = int((time.monotonic() - start) * 1000)
        content = response.choices[0].message.content if response.choices else ""
        return {
            "success": True,
            "response": content.strip()[:100],
            "latency_ms": latency_ms,
        }
    except asyncio.TimeoutError:
        return {"success": False, "error": "推理超时（30秒）"}
    except Exception as exc:
        return {"success": False, "error": wrap_llm_error(exc, model=model, base_url=base_url)}
