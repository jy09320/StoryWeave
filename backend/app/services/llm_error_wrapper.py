"""LLM error wrapping — provider-specific Chinese diagnostic messages.

Ported from InkOS packages/core/src/llm/provider.ts (wrapLLMError)

Converts raw API errors into actionable Chinese diagnostics:
- 400: temperature/model/format issues
- 401: bad API key
- 403: content filter / insufficient balance
- 429: rate limit
- Connection errors: wrong baseUrl / firewall
- 5xx: model not available / temporary outage
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def wrap_llm_error(
    error: Exception,
    *,
    provider: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
) -> str:
    """Wrap a raw LLM error into a Chinese diagnostic message.

    Returns a user-friendly Chinese error message with actionable suggestions.
    """
    text = str(error).lower()
    ctx = f"（provider={provider or '未知'}, model={model or '未知'}, url={base_url or '未知'}）"

    # 400 - Bad Request
    if "400" in text or "bad request" in text:
        detail = _extract_error_detail(error)
        msg = f"API 返回 400（请求参数错误）{ctx}"
        if detail:
            msg += f"\n上游详情：{detail}"
        msg += (
            "\n常见原因："
            "\n  1. temperature 超出模型允许范围（如 Moonshot kimi-k2.X 强制 temperature=1）"
            "\n  2. 模型名称不正确或未上架"
            "\n  3. max_tokens 超出模型上限"
        )
        return msg

    # 401 - Unauthorized
    if "401" in text or "unauthorized" in text:
        return f"API 返回 401（未授权）{ctx}\n请检查 API Key 是否正确。"

    # 403 - Forbidden
    if "403" in text or "forbidden" in text:
        return (
            f"API 返回 403（请求被拒绝）{ctx}\n"
            "可能原因：\n"
            "  1. API Key 无效或过期\n"
            "  2. API 提供方的内容审查拦截了请求\n"
            "  3. 账户余额不足"
        )

    # 429 - Rate Limit
    if "429" in text or "rate limit" in text or "too many requests" in text:
        return f"API 返回 429（请求过多）{ctx}\n请稍后重试，或检查 API 配额。"

    # Connection errors
    if any(phrase in text for phrase in (
        "connection error", "econnrefused", "enotfound", "fetch failed",
        "econnreset", "etimedout", "socket hang up", "terminated",
    )):
        return (
            f"无法连接到 API 服务{ctx}\n"
            "可能原因：\n"
            "  1. Base URL 地址不正确\n"
            "  2. 网络不通或被防火墙拦截\n"
            "  3. API 服务暂时不可用\n"
            "建议：检查 Base URL 是否包含完整路径（如 /v1）"
        )

    # 5xx - Server Error
    if any(phrase in text for phrase in ("500", "502", "503", "504", "server error", "internal error")):
        detail = _extract_error_detail(error)
        msg = f"API 返回 5xx（上游服务异常）{ctx}"
        if detail:
            msg += f"\n上游详情：{detail}"
        msg += (
            "\n可能原因：\n"
            "  1. 模型在列表中但推理服务未上架\n"
            "  2. 服务端临时故障\n"
            "  3. 当前 API Key 无权限调用该模型"
        )
        return msg

    # Model not available
    if "model_not_available" in text or "model not available" in text:
        return f"模型不可用{ctx}\n该模型可能已下线或当前 API Key 无权限访问。"

    # Generic fallback
    return f"AI 调用失败{ctx}\n{str(error)[:200]}"


def _extract_error_detail(error: Exception) -> str | None:
    """Try to extract a meaningful detail from the error object."""
    # Try common error body patterns
    for attr in ("response", "body", "error"):
        obj = getattr(error, attr, None)
        if obj and isinstance(obj, dict):
            for key in ("message", "detail", "reason"):
                if key in obj and isinstance(obj[key], str):
                    return obj[key][:200]
        if obj and isinstance(obj, str):
            return obj[:200]

    # Try JSON in the error message
    msg = str(error)
    try:
        import json
        # Find JSON in the message
        start = msg.find("{")
        if start >= 0:
            end = msg.rfind("}") + 1
            if end > start:
                parsed = json.loads(msg[start:end])
                if isinstance(parsed, dict):
                    err = parsed.get("error", {})
                    if isinstance(err, dict):
                        return err.get("message", "")[:200]
                    if isinstance(err, str):
                        return err[:200]
    except (json.JSONDecodeError, ValueError):
        pass

    return None


def is_retryable_error(error: Exception) -> bool:
    """Check if an error is retryable (transient)."""
    text = str(error).lower()
    # Check for transient HTTP status codes
    for attr in ("status_code", "status"):
        status = getattr(error, attr, None)
        if status in (429, 502, 503, 504):
            return True
    # Check for transient error phrases
    transient_phrases = (
        "rate limit", "too many requests", "temporarily unavailable",
        "service unavailable", "bad gateway", "gateway timeout",
        "econnreset", "etimedout", "socket hang up", "overloaded",
    )
    return any(phrase in text for phrase in transient_phrases)
