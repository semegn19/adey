"""Async Gemini LLM client with priority concurrency queue, model failover, and JSON repair."""

import asyncio
import json
import logging
from collections import deque
from typing import Any, Literal

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class LLMUnavailableError(RuntimeError):
    """Raised when no LLM key is configured or all configured Gemini endpoints fail."""


class _PrioritySemaphore:
    """Async concurrency limiter giving 'high' priority callers precedence over 'low'."""

    def __init__(self, limit: int) -> None:
        self._limit = max(1, limit)
        self._active = 0
        self._high_waiters: deque[asyncio.Future[None]] = deque()
        self._low_waiters: deque[asyncio.Future[None]] = deque()
        self._lock = asyncio.Lock()

    async def acquire(self, priority: Literal["high", "low"] = "low") -> None:
        fut: asyncio.Future[None] | None = None
        async with self._lock:
            if self._active < self._limit:
                self._active += 1
                return
            loop = asyncio.get_running_loop()
            fut = loop.create_future()
            if priority == "high":
                self._high_waiters.append(fut)
            else:
                self._low_waiters.append(fut)
        await fut

    def release(self) -> None:
        while self._high_waiters:
            fut = self._high_waiters.popleft()
            if not fut.done():
                fut.set_result(None)
                return
        while self._low_waiters:
            fut = self._low_waiters.popleft()
            if not fut.done():
                fut.set_result(None)
                return
        self._active = max(0, self._active - 1)


_SEMAPHORE: _PrioritySemaphore | None = None
_SEMAPHORE_LIMIT: int | None = None


def _get_semaphore(limit: int) -> _PrioritySemaphore:
    global _SEMAPHORE, _SEMAPHORE_LIMIT
    if _SEMAPHORE is None or _SEMAPHORE_LIMIT != limit:
        _SEMAPHORE = _PrioritySemaphore(limit)
        _SEMAPHORE_LIMIT = limit
    return _SEMAPHORE


def extract_json(raw: str | None) -> dict[str, Any] | list[Any] | None:
    """Extract the first balanced JSON object or array from model output."""
    cleaned = (raw or "").replace("```json", "").replace("```JSON", "").replace("```", "").strip()
    start_obj = cleaned.find("{")
    start_arr = cleaned.find("[")
    starts = [idx for idx in (start_obj, start_arr) if idx >= 0]
    if not starts:
        return None
    start = min(starts)
    open_ch = cleaned[start]
    close_ch = "}" if open_ch == "{" else "]"

    depth = 0
    in_str = False
    escaped = False
    for idx in range(start, len(cleaned)):
        ch = cleaned[idx]
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                try:
                    parsed = json.loads(cleaned[start : idx + 1])
                    if isinstance(parsed, (dict, list)):
                        return parsed
                except json.JSONDecodeError:
                    return None
    return None


def _build_gemini_payload(
    messages: list[dict[str, str]],
    *,
    model: str,
    max_tokens: int,
    temperature: float,
    json_mode: bool = False,
    extra_user_parts: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    system_parts: list[dict[str, str]] = []
    contents: list[dict[str, Any]] = []
    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if not content:
            continue
        if role == "system":
            system_parts.append({"text": content})
        else:
            gemini_role = "model" if role == "assistant" else "user"
            contents.append({"role": gemini_role, "parts": [{"text": content}]})

    if extra_user_parts:
        if contents and contents[-1]["role"] == "user":
            contents[-1]["parts"].extend(extra_user_parts)
        else:
            contents.append({"role": "user", "parts": list(extra_user_parts)})

    generation_config: dict[str, Any] = {
        "maxOutputTokens": max_tokens,
        "temperature": temperature,
    }
    if json_mode:
        generation_config["responseMimeType"] = "application/json"
    if "2.5" in model:
        generation_config["thinkingConfig"] = {"thinkingBudget": 0}
    elif "gemini-3" in model:
        generation_config["thinkingConfig"] = {"thinkingLevel": "MINIMAL"}

    payload: dict[str, Any] = {
        "contents": contents,
        "generationConfig": generation_config,
    }
    if system_parts:
        payload["systemInstruction"] = {"parts": system_parts}
    return payload


def _extract_gemini_text(data: dict[str, Any]) -> str:
    candidates = data.get("candidates") or []
    if not candidates:
        return ""
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict)).strip()


async def _call_gemini_once(
    client: httpx.AsyncClient,
    *,
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    max_tokens: int,
    temperature: float,
    json_mode: bool,
    extra_user_parts: list[dict[str, Any]] | None = None,
) -> str:
    url = f"{base_url.rstrip('/')}/models/{model}:generateContent"
    payload = _build_gemini_payload(
        messages,
        model=model,
        max_tokens=max_tokens,
        temperature=temperature,
        json_mode=json_mode,
        extra_user_parts=extra_user_parts,
    )
    resp = await client.post(
        url,
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        json=payload,
    )
    if resp.status_code == 429 or resp.status_code >= 500:
        raise LLMUnavailableError(f"Gemini transient HTTP {resp.status_code}: {resp.text[:160]}")
    if resp.status_code >= 400:
        raise LLMUnavailableError(f"Gemini HTTP {resp.status_code}: {resp.text[:200]}")
    data = resp.json()
    if "error" in data:
        raise LLMUnavailableError(f"Gemini API error: {str(data['error'])[:160]}")
    return _extract_gemini_text(data)


async def chat(
    messages: list[dict[str, str]],
    *,
    max_tokens: int = 1600,
    temperature: float = 0.2,
    priority: Literal["high", "low"] = "low",
    json_mode: bool = False,
    extra_user_parts: list[dict[str, Any]] | None = None,
    settings: Settings | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> str:
    """Call Gemini with priority queuing, transient retry, and fallback model chain."""
    cfg = settings or get_settings()
    if not cfg.GEMINI_API_KEY:
        raise LLMUnavailableError("GEMINI_API_KEY is not configured.")

    models = [cfg.GEMINI_MODEL, *[m for m in cfg.GEMINI_FALLBACK_MODELS if m != cfg.GEMINI_MODEL]]
    sem = _get_semaphore(cfg.RAG_LLM_CONCURRENCY)
    await sem.acquire(priority)
    try:
        owns_client = http_client is None
        client = http_client or httpx.AsyncClient(timeout=cfg.RAG_LLM_TIMEOUT_SECONDS)
        try:
            last_err: Exception | None = None
            for model in models:
                for attempt in range(2):
                    try:
                        text = await _call_gemini_once(
                            client,
                            base_url=cfg.GEMINI_BASE_URL,
                            api_key=cfg.GEMINI_API_KEY,
                            model=model,
                            messages=messages,
                            max_tokens=max_tokens,
                            temperature=temperature,
                            json_mode=json_mode,
                            extra_user_parts=extra_user_parts,
                        )
                        if text:
                            return text
                        raise LLMUnavailableError(f"Gemini returned empty text for {model}.")
                    except (httpx.RequestError, httpx.TimeoutException, LLMUnavailableError) as exc:
                        last_err = exc
                        if attempt == 0:
                            await asyncio.sleep(0.35)
                            continue
                        logger.warning("Gemini model %s failed: %s", model, exc)
                        break
            raise last_err or LLMUnavailableError("All Gemini models failed.")
        finally:
            if owns_client:
                await client.aclose()
    finally:
        sem.release()


async def chat_json(
    messages: list[dict[str, str]],
    *,
    max_tokens: int = 1200,
    temperature: float = 0.0,
    priority: Literal["high", "low"] = "low",
    retry_on_malformed: bool = True,
    settings: Settings | None = None,
) -> dict[str, Any] | list[Any] | None:
    """Request JSON output from Gemini with automatic doubled-budget retry if truncated."""
    try:
        raw = await chat(
            messages,
            max_tokens=max_tokens,
            temperature=temperature,
            priority=priority,
            json_mode=True,
            settings=settings,
        )
    except LLMUnavailableError:
        return None

    parsed = extract_json(raw)
    if parsed is not None:
        return parsed
    if not retry_on_malformed:
        return None

    try:
        raw2 = await chat(
            messages,
            max_tokens=max_tokens * 2,
            temperature=temperature,
            priority=priority,
            json_mode=True,
            settings=settings,
        )
    except LLMUnavailableError:
        return None
    return extract_json(raw2)
