"""LLM resilience layer — stream monitor, partial response salvage, transient retry.

Ported from InkOS packages/core/src/llm/provider.ts

Provides three resilience patterns:
1. StreamMonitor: periodic progress reports (elapsed time, char count)
2. PartialResponseError: salvage usable content when stream interrupts
3. with_transient_retry: retry on transient HTTP errors (429/502/503/504)
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, AsyncIterator, Callable, TypeVar

from app.services.llm_error_wrapper import ProviderFailure

logger = logging.getLogger(__name__)

# -- Constants --

TRANSIENT_LLM_RETRIES = 2
MIN_SALVAGEABLE_CHARS = 500
STREAM_MONITOR_INTERVAL_S = 30

# Transient HTTP status codes worth retrying
_TRANSIENT_STATUS_CODES = {429, 502, 503, 504}

# Transient error phrases
_TRANSIENT_PHRASES = (
    "temporarily unavailable",
    "service unavailable",
    "bad gateway",
    "gateway timeout",
    "too many requests",
    "rate limit",
    "overloaded",
    "please retry",
    "try again later",
    "terminated",
    "econnreset",
    "etimedout",
    "epipe",
    "socket hang up",
    "other side closed",
    "network socket disconnected",
    "connection error",
    "econnrefused",
    "fetch failed",
)


class PartialResponseError(Exception):
    """Stream interrupted but partial content is salvageable."""

    def __init__(self, partial_content: str, cause: Exception):
        super().__init__(f"Stream interrupted after {len(partial_content)} chars: {type(cause).__name__}")
        self.partial_content = partial_content
        self.cause = cause


class StreamMonitor:
    """Periodic progress reporter for LLM streaming.

    Usage:
        monitor = StreamMonitor(label="writer")
        async for chunk in stream:
            monitor.on_chunk(chunk)
            yield chunk
        monitor.stop()
    """

    def __init__(self, label: str = "llm", interval_s: int = STREAM_MONITOR_INTERVAL_S):
        self.label = label
        self.interval_s = interval_s
        self._start_time = time.monotonic()
        self._total_chars = 0
        self._chinese_chars = 0
        self._last_report_time = self._start_time
        self._stopped = False

    def on_chunk(self, text: str) -> None:
        """Record a chunk of generated text."""
        self._total_chars += len(text)
        self._chinese_chars += sum(1 for c in text if '一' <= c <= '鿿')
        now = time.monotonic()
        if now - self._last_report_time >= self.interval_s:
            self._report()
            self._last_report_time = now

    def stop(self) -> None:
        """Final report."""
        if not self._stopped:
            self._stopped = True
            self._report(status="done")

    def _report(self, status: str = "streaming") -> None:
        elapsed_ms = int((time.monotonic() - self._start_time) * 1000)
        logger.info(
            "[%s] %s: %dms, %d chars (%d Chinese), status=%s",
            self.label, "stream_progress",
            elapsed_ms, self._total_chars, self._chinese_chars, status,
        )

    @property
    def elapsed_ms(self) -> int:
        return int((time.monotonic() - self._start_time) * 1000)

    @property
    def total_chars(self) -> int:
        return self._total_chars

    @property
    def chinese_chars(self) -> int:
        return self._chinese_chars


def is_transient_error(error: Exception) -> bool:
    """Check if an error is transient and worth retrying."""
    text = str(error).lower()
    if isinstance(error, ProviderFailure):
        return error.kind in {"throttled", "connection", "upstream"}
    # Check status codes
    status = getattr(error, "status_code", None)
    if status in _TRANSIENT_STATUS_CODES:
        return True
    # Check error message phrases
    return any(phrase in text for phrase in _TRANSIENT_PHRASES)


T = TypeVar("T")


async def with_transient_retry(
    fn: Callable[[], Any],
    *,
    max_retries: int = TRANSIENT_LLM_RETRIES,
    label: str = "llm",
) -> T:
    """Retry a function on transient errors with linear backoff.

    Args:
        fn: Async callable to retry
        max_retries: Max retry attempts (default 2)
        label: Label for logging

    Returns:
        Result of fn()

    Raises:
        The last error if all retries exhausted
    """
    last_error: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            return await fn()
        except Exception as error:
            last_error = error
            if attempt >= max_retries or not is_transient_error(error):
                raise
            wait_ms = 800 * (attempt + 1)
            logger.warning(
                "[%s] Transient error (attempt %d/%d), retrying in %dms: %s",
                label, attempt + 1, max_retries + 1, wait_ms, type(error).__name__,
            )
            await asyncio.sleep(wait_ms / 1000)
    raise last_error  # type: ignore[misc]


async def stream_with_salvage(
    stream: AsyncIterator[str],
    *,
    label: str = "llm",
    on_progress: Callable[[StreamMonitor], None] | None = None,
) -> AsyncIterator[str]:
    """Wrap a stream with monitoring and partial response salvage.

    If the stream interrupts after receiving >= MIN_SALVAGEABLE_CHARS,
    the partial content is available via PartialResponseError.
    """
    monitor = StreamMonitor(label=label)
    collected: list[str] = []
    try:
        async for chunk in stream:
            monitor.on_chunk(chunk)
            collected.append(chunk)
            if on_progress:
                on_progress(monitor)
            yield chunk
    except Exception as exc:
        partial = "".join(collected)
        if len(partial) >= MIN_SALVAGEABLE_CHARS:
            logger.warning(
                "[%s] Stream interrupted after %d chars, salvaging partial response: %s",
                label, len(partial), type(exc).__name__,
            )
            raise PartialResponseError(partial, exc) from exc
        raise
    finally:
        monitor.stop()
