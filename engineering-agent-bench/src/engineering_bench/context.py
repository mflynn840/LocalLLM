"""Conservative context estimates and turn-preserving deterministic compaction."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any


def estimate(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> int:
    """Count the UTF-8 bytes in the serialized request messages and tool schemas."""
    payload = {"messages": messages, "tools": tools or []}
    return len(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def compact(
    messages: list[dict[str, Any]],
    limit: int,
    tools: list[dict[str, Any]] | None = None,
    counter: Callable[[list[dict[str, Any]], list[dict[str, Any]] | None], int] | None = None,
) -> tuple[list[dict[str, Any]], int]:
    measure = counter or estimate
    before = measure(messages, tools)
    if before <= limit:
        return messages, 0
    retained = list(messages[:2])
    groups: list[list[dict[str, Any]]] = []
    for message in messages[2:]:
        if message.get("role") == "assistant" or not groups:
            groups.append([])
        groups[-1].append(message)
    while (
        len(groups) > 1
        and measure(retained + [m for group in groups for m in group], tools) > limit
    ):
        groups.pop(0)
    result = retained + [m for group in groups for m in group]
    final_size = measure(result, tools)
    if final_size > limit:
        raise ValueError("context exceeds configured limit even after compaction")
    return result, before - final_size
