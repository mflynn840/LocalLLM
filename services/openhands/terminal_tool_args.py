"""Narrow, safe recovery for malformed OpenHands terminal tool arguments."""

from __future__ import annotations

import ast
import json
from collections.abc import Callable
from json import JSONDecodeError
from typing import Any


TERMINAL_TOOL_NAMES = frozenset({"terminal", "TerminalTool"})
MAX_LITERAL_ARGUMENT_CHARS = 1_000_000


def parse_terminal_tool_arguments(
    raw_arguments: str,
    parser: Callable[[str], dict[str, Any]],
) -> tuple[dict[str, Any], str]:
    """Parse terminal arguments and normalize only safe, unambiguous cases.

    Qwen can emit a Python dict literal instead of JSON. ``literal_eval`` only
    accepts Python literals, so this does not evaluate executable code. Other
    tools continue to use the SDK's strict JSON parser without this fallback.
    """
    if not isinstance(raw_arguments, str):
        raise TypeError("Terminal tool arguments must be a string.")
    if not raw_arguments.strip():
        raw_arguments = '{"command": ""}'
    try:
        arguments = parser(raw_arguments)
    except JSONDecodeError as original_error:
        if len(raw_arguments) > MAX_LITERAL_ARGUMENT_CHARS:
            raise original_error
        try:
            literal = ast.literal_eval(raw_arguments)
            if not isinstance(literal, dict):
                raise ValueError("Terminal arguments must be an object.")
            normalized_json = json.dumps(literal)
            arguments = parser(normalized_json)
            raw_arguments = normalized_json
        except (SyntaxError, ValueError, TypeError, RecursionError, MemoryError):
            raise original_error
    if arguments.get("reset") is True and "command" not in arguments:
        arguments["command"] = ""
        raw_arguments = json.dumps(arguments)
    return arguments, raw_arguments
