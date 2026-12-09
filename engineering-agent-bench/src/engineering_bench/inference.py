"""OpenAI-compatible HTTP transport and deterministic retry handling."""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from .core import Model
from .plugins import resolve


class InferenceError(RuntimeError):
    def __init__(self, message: str, attempts: list[dict[str, Any]]):
        super().__init__(message)
        self.attempts = attempts


class InferenceCancelled(RuntimeError):
    pass


async def _http_request(
    url: str, headers: dict[str, str], payload: dict[str, Any], timeout: float, stream: bool
) -> dict[str, Any]:
    body = {
        **payload,
        **({"stream": True, "stream_options": {"include_usage": True}} if stream else {}),
    }
    limit = max(
        1048576, int(payload.get("max_tokens", payload.get("max_completion_tokens", 1024))) * 128
    )
    message: dict[str, Any] = {"role": "assistant", "content": ""}
    calls: dict[int, dict[str, Any]] = {}
    usage = None
    done = False
    finish_reason = None
    first_token = None
    started = time.monotonic()
    buffer = b""
    received = 0
    async with httpx.AsyncClient(timeout=timeout) as client:  # noqa: SIM117 - explicit client lifetime
        async with client.stream("POST", url, headers=headers, json=body) as response:
            response.raise_for_status()
            async for chunk_bytes in response.aiter_bytes():
                received += len(chunk_bytes)
                if received > limit:
                    raise ValueError("model response exceeds configured safety limit")
                buffer += chunk_bytes
                if not stream:
                    continue
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    line = line.strip()
                    if not line.startswith(b"data:"):
                        continue
                    content = line[5:].strip()
                    if content == b"[DONE]":
                        done = True
                        break
                    chunk = json.loads(content)
                    if chunk.get("usage") is not None:
                        usage = chunk["usage"]
                    for choice in chunk.get("choices") or []:
                        if choice.get("finish_reason") is not None:
                            finish_reason = choice["finish_reason"]
                        delta = choice.get("delta") or {}
                        if delta.get("content"):
                            message["content"] += delta["content"]
                            first_token = (
                                first_token
                                if first_token is not None
                                else time.monotonic() - started
                            )
                        for call in delta.get("tool_calls") or []:
                            current = calls.setdefault(
                                call["index"],
                                {
                                    "id": "",
                                    "type": "function",
                                    "function": {"name": "", "arguments": ""},
                                },
                            )
                            if call.get("id"):
                                current["id"] += call["id"]
                            function = call.get("function") or {}
                            current["function"]["name"] += function.get("name") or ""
                            current["function"]["arguments"] += function.get("arguments") or ""
                            first_token = (
                                first_token
                                if first_token is not None
                                else time.monotonic() - started
                            )
                if done:
                    break
    if not stream:
        value: dict[str, Any] = json.loads(buffer)
        return value
    if not done:
        raise ValueError("interrupted streaming response: missing [DONE]")
    if calls:
        message["tool_calls"] = [calls[i] for i in sorted(calls)]
    return {
        "choices": [{"message": message, "finish_reason": finish_reason}],
        "usage": usage,
        "_bench_ttft_seconds": first_token,
    }


async def _bounded_request(
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout: float,
    stream: bool,
    cancel: Path | None,
) -> dict[str, Any]:
    request_task = asyncio.create_task(_http_request(url, headers, payload, timeout, stream))
    try:
        async with asyncio.timeout(timeout):
            while True:
                finished, _ = await asyncio.wait({request_task}, timeout=min(0.1, timeout))
                if finished:
                    return request_task.result()
                if cancel is not None and cancel.exists():
                    raise InferenceCancelled("inference cancelled by user")
    finally:
        if not request_task.done():
            request_task.cancel()
            await asyncio.gather(request_task, return_exceptions=True)


def request(
    model: Model,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    remaining: float | None = None,
    token_limit: int | None = None,
    post: Callable[..., httpx.Response] | None = None,
    cancel: Path | None = None,
) -> dict[str, Any]:
    if model.backend not in ("openai", "fake"):
        backend = resolve("engineering_bench.models", model.backend)
        return backend(model, messages, tools, remaining, token_limit)
    if not model.endpoint:
        raise ValueError("OpenAI-compatible endpoint is required")
    url = urlsplit(model.endpoint)
    if (
        url.scheme not in ("http", "https")
        or not url.hostname
        or url.username
        or url.password
        or url.query
        or url.fragment
    ):
        raise ValueError("endpoint must be an HTTP(S) URL without credentials, query, or fragment")
    headers: dict[str, str] = {}
    if model.api_key_env:
        token = os.getenv(model.api_key_env)
        if not token:
            raise ValueError(f"missing authentication environment variable {model.api_key_env}")
        headers["Authorization"] = f"Bearer {token}"
    maximum = min(model.max_tokens, token_limit) if token_limit is not None else model.max_tokens
    payload: dict[str, Any] = {"model": model.model, "messages": messages}
    payload[
        "max_completion_tokens" if "max_completion_tokens" in model.capabilities else "max_tokens"
    ] = maximum
    if tools:
        payload["tools"] = tools
    if model.temperature is not None:
        payload["temperature"] = model.temperature
    if model.top_p is not None:
        payload["top_p"] = model.top_p
    if model.presence_penalty is not None:
        payload["presence_penalty"] = model.presence_penalty
    if model.reasoning is not None:
        if "reasoning" not in model.capabilities:
            raise ValueError("reasoning configured but not declared as a server capability")
        payload["reasoning"] = model.reasoning
    for key in ("top_k", "seed"):
        value = getattr(model, key)
        if value is not None:
            if key not in model.capabilities:
                raise ValueError(f"{key} configured but not declared as a server capability")
            payload[key] = value
    deadline = time.monotonic() + (remaining if remaining is not None else model.timeout_seconds)
    attempts: list[dict[str, Any]] = []
    for attempt in range(model.max_retries + 1):
        timeout = min(model.timeout_seconds, deadline - time.monotonic())
        if timeout <= 0:
            raise InferenceError(
                "inference deadline exhausted; failed-request token usage is unknown", attempts
            )
        started = time.monotonic()
        try:
            if post is not None and not model.stream:
                response = post(
                    model.endpoint.rstrip("/") + "/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=timeout,
                )
                response.raise_for_status()
                status_code = response.status_code
                data = response.json()
            else:
                data = asyncio.run(
                    _bounded_request(
                        model.endpoint.rstrip("/") + "/chat/completions",
                        headers,
                        payload,
                        timeout,
                        model.stream,
                        cancel,
                    )
                )
                status_code = 200
            if (
                not isinstance(data, dict)
                or not isinstance(data.get("choices"), list)
                or not data["choices"]
            ):
                raise ValueError("malformed inference response: missing choices")
            attempts.append(
                {
                    "attempt": attempt + 1,
                    "status": status_code,
                    "latency_seconds": time.monotonic() - started,
                }
            )
            data["_bench_attempts"] = attempts
            data["_bench_usage_source"] = "server"
            return data
        except (
            httpx.TimeoutException,
            httpx.TransportError,
            httpx.HTTPStatusError,
            TimeoutError,
        ) as exc:
            status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
            retryable = status is None or status == 429 or status >= 500
            attempts.append(
                {
                    "attempt": attempt + 1,
                    "status": status,
                    "error": type(exc).__name__,
                    "latency_seconds": time.monotonic() - started,
                    "tokens_consumed": None,
                }
            )
            if not retryable or attempt >= model.max_retries:
                # Do not include URLs, response bodies, or credentials in the exception.
                raise InferenceError(
                    f"inference request failed ({type(exc).__name__}, status={status}, attempts={len(attempts)}); tokens on failed requests unknown",
                    attempts,
                ) from exc
            if cancel is not None and cancel.exists():
                raise InferenceCancelled("inference cancelled by user") from exc
            delay = min(0.25 * (2**attempt), max(0, deadline - time.monotonic()))
            if delay:
                time.sleep(delay)
    raise RuntimeError("inference retry loop ended unexpectedly")
