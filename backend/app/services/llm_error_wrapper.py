"""Classify provider failures without echoing their messages or response bodies."""

from __future__ import annotations

import re

import httpx
from fastapi import HTTPException

_CODES = {
    "credentials": {"invalid_api_key", "invalid_key", "authentication_error", "invalid_authentication", "invalidapikey"},
    "quota": {"insufficient_quota", "insufficient_balance", "billing_hard_limit_reached", "credit_balance_too_low",
              "balance_insufficient", "arrearage", "account_overdue", "quota_exhausted"},
    "model": {"model_not_found", "unsupported_model", "model_not_available", "model_not_supported", "modelnotfound"},
    "throttled": {"rate_limit_exceeded", "rate_limit_error", "too_many_requests", "requests_limit_reached"},
    "connection": {"timeout", "request_timeout", "connection_error", "api_connection_error"},
}

_HINTS = {
    "credentials": "API Key 无效或已过期，请重新填写。",
    "quota": "余额或可用额度不足，请检查提供商账户。",
    "model": "模型不可用，请检查模型 ID 或更换模型。",
    "throttled": "请求过多，请稍后重试。",
    "connection": "无法连接到模型服务或请求超时，请检查连接和 Base URL。",
    "forbidden": "请求被拒绝，请检查服务权限或内容审查限制。",
    "parameters": "请求参数错误，请核对模型支持的 temperature 和输出长度。",
    "upstream": "上游服务异常，请稍后重试。",
    "unknown": "AI 调用失败，请检查模型配置后重试。",
}


def _status(error: Exception) -> int | None:
    status = getattr(error, "status_code", None) or getattr(error, "status", None)
    if status is None:
        status = getattr(getattr(error, "response", None), "status_code", None)
    if str(status).isdigit() and len(str(status)) == 3:
        return int(status)
    match = re.match(r"^(?:error code: *)?([45]\d{2})\b", str(error), re.I)
    return int(match[1]) if match else None


class ProviderFailure(HTTPException):
    """Keep just the safe classification and hint across the SDK boundary."""

    def __init__(self, error: Exception):
        self.kind = failure_kind(error)
        super().__init__(429 if self.kind == "throttled" else 502, wrap_llm_error(error))


def failure_kind(error: Exception) -> str:
    if isinstance(error, ProviderFailure):
        return error.kind
    body = getattr(error, "body", None)
    fields = body if isinstance(body, dict) else {}
    nested = fields.get("error")
    if isinstance(nested, dict):
        fields = nested
    for field in (fields.get("code"), getattr(error, "code", None), fields.get("type"), getattr(error, "type", None)):
        if isinstance(field, str):
            for kind, codes in _CODES.items():
                if field.lower() in codes:
                    return kind
    status = _status(error)
    known = {401: "credentials", 402: "quota", 408: "connection", 429: "throttled", 504: "connection"}
    if status in known:
        return known[status]
    text = str(error).lower()
    if isinstance(error, (TimeoutError, ConnectionError, httpx.TransportError)) or any(
        term in text for term in ("timed out", "timeout", "connection error", "econnrefused", "enotfound",
                                  "fetch failed", "econnreset", "etimedout", "socket hang up")
    ):
        return "connection"
    if any(term in text for term in ("model_not_available", "model not available", "model not found", "unsupported model")):
        return "model"
    if status == 403 or "forbidden" in text:
        return "forbidden"
    if status == 400 or "bad request" in text:
        return "parameters"
    if status and status >= 500:
        return "upstream"
    if "unauthorized" in text:
        return "credentials"
    if "rate limit" in text or "too many requests" in text:
        return "throttled"
    return "unknown"


def public_error(error: Exception) -> str:
    if isinstance(error, HTTPException) and isinstance(error.detail, str):
        return error.detail
    return wrap_llm_error(error)


def wrap_llm_error(
    error: Exception,
    *,
    provider: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
) -> str:
    if isinstance(error, ProviderFailure):
        return error.detail
    kind = failure_kind(error)
    status = _status(error)
    context = f"（provider={provider}, model={model}）" if provider and model else ""
    prefix = f"API 返回 {status} " if status else ""
    return prefix + _HINTS[kind] + context


def is_retryable_error(error: Exception) -> bool:
    """Check if an error is retryable (transient)."""
    if failure_kind(error) in {"quota", "credentials", "model"}:
        return False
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
