"""Deterministic UTF-8 output ceiling for local MCP tools."""
from __future__ import annotations

import functools
import inspect
import json

MAX_MCP_OUTPUT_BYTES = 32_000
_TEXT_MARKER = "\\n...[truncated: MCP output exceeded 32000 UTF-8 bytes]"


def _dump(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _size(value) -> int:
    return len(_dump(value).encode("utf-8"))


def _get_parent(value, path):
    parent = value
    for part in path[:-1]:
        parent = parent[part]
    return parent, path[-1]


def _list_paths(value, path=()):
    found = []
    if isinstance(value, dict):
        for key, item in value.items():
            found.extend(_list_paths(item, path + (key,)))
    elif isinstance(value, list):
        if value:
            found.append((path, _size(value[-1])))
        for index, item in enumerate(value):
            found.extend(_list_paths(item, path + (index,)))
    return found


def _string_paths(value, path=()):
    found = []
    if isinstance(value, dict):
        for key, item in value.items():
            found.extend(_string_paths(item, path + (key,)))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found.extend(_string_paths(item, path + (index,)))
    elif isinstance(value, str):
        found.append((path, len(value.encode("utf-8"))))
    return found


def _clip_largest_string(value, path) -> bool:
    parent, key = _get_parent(value, path)
    original = parent[key]
    raw = original.encode("utf-8")
    marker = "...[truncated]"
    low, high = 0, len(raw)
    while low < high:
        middle = (low + high + 1) // 2
        parent[key] = raw[:middle].decode("utf-8", errors="ignore") + marker
        if _size(value) <= MAX_MCP_OUTPUT_BYTES:
            low = middle
        else:
            high = middle - 1
    parent[key] = raw[:low].decode("utf-8", errors="ignore") + marker
    return True


def bound_tool_output(value):
    """Return a JSON-safe result within the shared serialized byte budget."""
    string_result = isinstance(value, str)
    if isinstance(value, str):
        original_string = value
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            raw = value.encode("utf-8")
            if len(raw) <= MAX_MCP_OUTPUT_BYTES:
                return value
            marker = _TEXT_MARKER
            keep = MAX_MCP_OUTPUT_BYTES - len(marker.encode("utf-8"))
            return raw[:keep].decode("utf-8", errors="ignore") + marker
        value = parsed
    try:
        if _size(value) <= MAX_MCP_OUTPUT_BYTES:
            return original_string if string_result else value
        if isinstance(value, list):
            result = {"results": value}
        elif isinstance(value, dict):
            result = json.loads(_dump(value))
        else:
            result = {"result": value}
    except (TypeError, ValueError):
        return bound_tool_output(str(value))

    result["output_truncated"] = True
    result["output_limit_bytes"] = MAX_MCP_OUTPUT_BYTES
    result["omitted_items"] = 0
    while _size(result) > MAX_MCP_OUTPUT_BYTES:
        lists = _list_paths(result)
        if lists:
            path, _ = max(lists, key=lambda item: (item[1], tuple(map(str, item[0]))))
            parent, key = _get_parent(result, path)
            parent[key].pop()
            result["omitted_items"] += 1
            continue
        strings = [(path, size) for path, size in _string_paths(result)
                   if path and path[0] not in {"output_truncated", "output_limit_bytes", "omitted_items"}]
        if strings:
            path, _ = max(strings, key=lambda item: (item[1], tuple(map(str, item[0]))))
            _clip_largest_string(result, path)
            break
        raise ValueError("MCP result exceeds the serialized output limit and cannot be truncated safely")
    if _size(result) > MAX_MCP_OUTPUT_BYTES:
        raise ValueError("MCP result exceeded the serialized output limit after truncation")
    return _dump(result) if string_result else result


def bounded_output(function):
    """Bound sync or async tool returns while preserving their SDK signatures."""
    if inspect.iscoroutinefunction(function):
        @functools.wraps(function)
        async def async_wrapper(*args, **kwargs):
            return bound_tool_output(await function(*args, **kwargs))
        return async_wrapper

    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        return bound_tool_output(function(*args, **kwargs))
    return wrapper

