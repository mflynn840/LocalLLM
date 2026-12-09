"""Exact OpenAI prompt counting through Strata's shared chat-template path."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlsplit


class TokenizerError(RuntimeError):
    """The configured exact tokenizer could not count a prompt."""


class QwenTokenCounter:
    """Strict counter: configured exact token counting never silently falls back."""

    def __init__(self, endpoint: str, model: str, api_key: str, timeout: float = 5.0):
        parsed = urlsplit(endpoint)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("tokenizer endpoint must be an HTTP(S) URL without credentials or query")
        if not api_key:
            raise ValueError("tokenizer API key is empty")
        self.endpoint = endpoint
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self._cached_body: bytes | None = None
        self._cached_count: int | None = None

    def count(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None
    ) -> int:
        payload: dict[str, Any] = {"model": self.model, "messages": messages}
        if tools:
            payload["tools"] = tools
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if body == self._cached_body and self._cached_count is not None:
            return self._cached_count
        request = urllib.request.Request(
            self.endpoint,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "x-api-key": self.api_key,
                "Authorization": f"Bearer {self.api_key}",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read(64 * 1024))
        except (OSError, ValueError, urllib.error.URLError) as exc:
            raise TokenizerError(f"Strata exact token count failed ({type(exc).__name__})") from exc
        count = result.get("prompt_tokens") if isinstance(result, dict) else None
        if not isinstance(count, int) or count < 0:
            raise TokenizerError("Strata exact token count response is malformed")
        self._cached_body = body
        self._cached_count = count
        return count


def configured_counter(model: Any) -> QwenTokenCounter | None:
    """Build the configured counter; endpoint errors never trigger byte fallback."""
    endpoint = getattr(model, "tokenizer_endpoint", None)
    if not endpoint:
        return None
    key_name = getattr(model, "tokenizer_api_key_env", None)
    api_key = os.getenv(key_name, "") if key_name else ""
    return QwenTokenCounter(endpoint, model.model, api_key)
