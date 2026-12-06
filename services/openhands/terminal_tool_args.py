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
        arguments = None
        try:
            literal = ast.literal_eval(raw_arguments)
            if isinstance(literal, dict):
                arguments = literal
        except (SyntaxError, ValueError, TypeError, RecursionError, MemoryError):
            pass
        if arguments is None:
            # Some tool-call adapters wrap otherwise valid JSON with a short
            # label or closing tag. Recover only an object that explicitly
            # contains a terminal field, never arbitrary JSON from the text.
            decoder = json.JSONDecoder()
            candidates = 0
            for index, character in enumerate(raw_arguments):
                if character != "{":
                    continue
                candidates += 1
                if candidates > 32:
                    break
                try:
                    value, _end = decoder.raw_decode(raw_arguments, index)
                except JSONDecodeError:
                    continue
                if isinstance(value, dict) and ("command" in value or "reset" in value):
                    arguments = value
                    break
        if arguments is None:
            raise original_error
        normalized_json = json.dumps(arguments)
        arguments = parser(normalized_json)
        raw_arguments = normalized_json
    if arguments.get("reset") is True and "command" not in arguments:
        arguments["command"] = ""
        raw_arguments = json.dumps(arguments)
    return arguments, raw_arguments
