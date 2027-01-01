"""Tests for llm_error_wrapper module."""

from __future__ import annotations

import pytest

from app.services.llm_error_wrapper import is_retryable_error, wrap_llm_error


class TestWrapLLMError:
    """Test error wrapping."""

    def test_400_error(self):
        err = Exception("400 Bad Request: invalid temperature")
        msg = wrap_llm_error(err, provider="deepseek", model="deepseek-chat")
        assert "400" in msg
        assert "请求参数错误" in msg
        assert "temperature" in msg

    def test_401_error(self):
        err = Exception("401 Unauthorized")
        msg = wrap_llm_error(err)
        assert "401" in msg
        assert "API Key" in msg

    def test_403_error(self):
        err = Exception("403 Forbidden")
        msg = wrap_llm_error(err)
        assert "403" in msg
        assert "余额不足" in msg or "审查" in msg

    def test_429_error(self):
        err = Exception("429 Too Many Requests")
        msg = wrap_llm_error(err)
        assert "429" in msg
        assert "请求过多" in msg

    def test_connection_error(self):
        err = Exception("Connection error: ECONNREFUSED")
        msg = wrap_llm_error(err, base_url="https://api.example.com/v1")
        assert "无法连接" in msg
        assert "Base URL" in msg

    def test_502_error(self):
        err = Exception("502 Bad Gateway")
        msg = wrap_llm_error(err)
        assert "5xx" in msg or "502" in msg
        assert "上游服务异常" in msg

    def test_model_not_available(self):
        err = Exception("model_not_available: model not found")
        msg = wrap_llm_error(err)
        assert "不可用" in msg or "下线" in msg

    def test_generic_error(self):
        err = Exception("Something weird happened")
        msg = wrap_llm_error(err)
        assert "AI 调用失败" in msg

    def test_context_included(self):
        err = Exception("401 Unauthorized")
        msg = wrap_llm_error(err, provider="deepseek", model="deepseek-r1", base_url="https://api.deepseek.com/v1")
        assert "deepseek" in msg
        assert "deepseek-r1" in msg


@pytest.mark.parametrize(("status", "code", "expected"), [
    (429, "insufficient_quota", "检查提供商账户"),
    (429, "rate_limit_exceeded", "稍后重试"),
    (403, "invalid_api_key", "重新填写"),
    (400, "model_not_found", "更换模型"),
    (404, "unsupported_model", "更换模型"),
    (402, None, "检查提供商账户"),
    (408, None, "检查连接"),
    (504, None, "检查连接"),
])
def test_code_precedes_status_and_untrusted_message(status, code, expected):
    error = RuntimeError("401 429 should-not-appear")
    error.status_code = status
    error.body = {"error": {"code": code}}
    message = wrap_llm_error(error, base_url="https://private.invalid")
    assert expected in message and "should-not-appear" not in message and "private.invalid" not in message
    if code == "rate_limit_exceeded":
        assert "余额" not in message


def test_timeout_and_sdk_type_are_safe():
    assert "检查连接" in wrap_llm_error(TimeoutError("do-not-echo"))
    error = RuntimeError("not-for-output")
    error.body = {"type": "authentication_error"}
    assert "重新填写" in wrap_llm_error(error)


class TestIsRetryableError:
    """Test retryable error detection."""

    def test_429_is_retryable(self):
        assert is_retryable_error(Exception("429 Too Many Requests")) is True

    def test_502_is_retryable(self):
        assert is_retryable_error(Exception("502 Bad Gateway")) is True

    def test_503_is_retryable(self):
        assert is_retryable_error(Exception("503 Service Unavailable")) is True

    def test_rate_limit_is_retryable(self):
        assert is_retryable_error(Exception("rate limit exceeded")) is True

    def test_400_not_retryable(self):
        assert is_retryable_error(Exception("400 Bad Request")) is False

    def test_401_not_retryable(self):
        assert is_retryable_error(Exception("401 Unauthorized")) is False

    def test_connection_reset_is_retryable(self):
        assert is_retryable_error(Exception("ECONNRESET")) is True

    def test_timeout_is_retryable(self):
        assert is_retryable_error(Exception("ETIMEDOUT")) is True
