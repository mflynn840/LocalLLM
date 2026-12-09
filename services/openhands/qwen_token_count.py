"""Use Strata's OpenAI-template tokenizer for exact OpenHands Qwen prompt counts."""

from __future__ import annotations

import functools
import json
import logging
import os
import threading
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)
_INSTALL_LOCK = threading.Lock()
_STATUS_LOCK = threading.Lock()
_EXACT_CALLS = 0
_FALLBACK_CALLS = 0
_FALLBACK_LOGGED = False
_SUPPORTED_ALIAS = "qwen4-35b-a3b-heretic"


def _server_url() -> str:
    base = os.environ.get("OPENHANDS_MODEL_SERVER_URL", "").strip().rstrip("/")
    if base.endswith("/v1"):
        base = base[:-3]
    parsed = urlsplit(base)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        return ""
    return base + "/v1/chat/completions/count_tokens"


def _is_qwen4_route(model: str) -> bool:
    alias = (
        os.environ.get("MODEL_QUEUE_BACKEND_ALIAS")
        or os.environ.get("OPENHANDS_DEFAULT_MODEL_ALIAS")
        or ""
    ).strip().lower()
    model = model.lower()
    if alias != _SUPPORTED_ALIAS:
        return False
    return (
        _SUPPORTED_ALIAS in model
        or model
        in {
            os.environ.get("LLM_MODEL", "litellm_proxy/local-model").lower(),
            "litellm_proxy/local-model",
            "local-model",
        }
    )


def count_qwen_tokens(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    *,
    model: str | None = None,
    reasoning_effort: str | None = None,
    extended_thinking_budget: int | None = None,
) -> int | None:
    """Count an OpenAI-shaped prompt with Strata's production chat template.

    Unsupported multimodal inputs or endpoint errors return ``None`` so the
    caller can use the SDK estimate and increment its fallback counter.
    """
    endpoint = _server_url()
    api_key = os.environ.get("OPENHANDS_MODEL_SERVER_API_KEY", "")
    alias = model or os.environ.get("MODEL_QUEUE_BACKEND_ALIAS") or os.environ.get(
        "OPENHANDS_DEFAULT_MODEL_ALIAS", ""
    )
    if not endpoint or not api_key or alias.strip().lower() != _SUPPORTED_ALIAS:
        return None

    payload: dict[str, Any] = {"model": alias, "messages": messages}
    if tools:
        payload["tools"] = tools
    if reasoning_effort:
        payload["reasoning_effort"] = reasoning_effort
    if extended_thinking_budget is not None:
        payload["extended_thinking_budget"] = extended_thinking_budget
    try:
        request = urllib.request.Request(
            endpoint,
            data=json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {api_key}",
                "x-api-key": api_key,
                "Content-Type": "application/json",
            },
        )
        timeout = max(0.25, min(10.0, float(os.environ.get("OPENHANDS_TOKEN_COUNT_TIMEOUT", "5"))))
        with urllib.request.urlopen(request, timeout=timeout) as response:
            result = json.loads(response.read(64 * 1024))
        count = result.get("prompt_tokens") if isinstance(result, dict) else None
        return count if isinstance(count, int) and count >= 0 else None
    except (OSError, ValueError, TypeError, KeyError, urllib.error.URLError):
        return None


def counter_status() -> dict[str, int]:
    with _STATUS_LOCK:
        return {"exact_calls": _EXACT_CALLS, "fallback_calls": _FALLBACK_CALLS}


def install_exact_qwen_token_count(llm_class: type | None = None) -> None:
    """Use Strata's matching OpenAI chat-template count for Qwen4 prompts."""
    global _EXACT_CALLS, _FALLBACK_CALLS, _FALLBACK_LOGGED
    if llm_class is None:
        from openhands.sdk.llm import LLM as llm_class

    with _INSTALL_LOCK:
        if getattr(llm_class, "_localllm_qwen_token_counter_installed", False):
            return
        original = llm_class.get_token_count

        @functools.wraps(original)
        def get_token_count(self, messages, tools=None, add_security_risk_prediction=False):
            global _EXACT_CALLS, _FALLBACK_CALLS, _FALLBACK_LOGGED
            if _is_qwen4_route(str(getattr(self, "model", ""))):
                try:
                    formatted_messages = self.format_messages_for_llm(messages)
                    openai_tools = [
                        tool.to_openai_tool(
                            add_security_risk_prediction=add_security_risk_prediction,
                        )
                        for tool in tools or []
                    ]
                    if self.should_mock_tool_calls(openai_tools):
                        formatted_messages, _ = self.pre_request_prompt_mock(
                            formatted_messages,
                            openai_tools,
                            {},
                            include_security_params=add_security_risk_prediction,
                        )
                        openai_tools = []
                    exact_count = count_qwen_tokens(
                        formatted_messages,
                        openai_tools,
                        reasoning_effort=getattr(self, "reasoning_effort", None),
                        extended_thinking_budget=getattr(self, "extended_thinking_budget", None),
                    )
                    if exact_count is not None:
                        with _STATUS_LOCK:
                            _EXACT_CALLS += 1
                        return exact_count
                except Exception:
                    logger.debug("Exact Qwen token counting could not represent this prompt", exc_info=True)
                with _STATUS_LOCK:
                    _FALLBACK_CALLS += 1
                    report_fallback = not _FALLBACK_LOGGED
                    _FALLBACK_LOGGED = True
                if report_fallback:
                    logger.warning(
                        "Strata OpenAI-template Qwen token counting is unavailable for this prompt; "
                        "using the OpenHands SDK estimate."
                    )
            return original(self, messages, tools, add_security_risk_prediction)

        llm_class.get_token_count = get_token_count
        llm_class._localllm_qwen_token_counter_installed = True
