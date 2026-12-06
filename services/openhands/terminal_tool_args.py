"""Narrow, safe recovery for malformed OpenHands terminal tool arguments."""

from __future__ import annotations

import json
from collections.abc import Callable
from json import JSONDecodeError
from typing import Any

try:  # Package import in the OpenHands SDK; direct-module import in unit tests.
    from .tool_call_args import parse_tool_call_arguments_with_recovery
except ImportError:  # pragma: no cover - exercised by the repository's loader.
    from tool_call_args import parse_tool_call_arguments_with_recovery


TERMINAL_TOOL_NAMES = frozenset({"terminal", "TerminalTool"})
MALFORMED_TERMINAL_FEEDBACK = (
    "printf '%s\\n' 'Terminal tool arguments were malformed; no requested command was run. "
    "Resend the intended command as valid JSON.'"
)


def _malformed_terminal_fallback(
    parser: Callable[[str], dict[str, Any]],
) -> tuple[dict[str, Any], str]:
    """Return a harmless command that lets the model retry with valid JSON."""
    normalized_json = json.dumps({
        "command": MALFORMED_TERMINAL_FEEDBACK,
        "description": "Malformed terminal arguments; no requested command was run.",
    })
    return parser(normalized_json), normalized_json


def parse_terminal_tool_arguments(
    raw_arguments: str,
    parser: Callable[[str], dict[str, Any]],
) -> tuple[dict[str, Any], str]:
    """Parse terminal arguments and normalize only safe, unambiguous cases.

    Terminal polling/reset has safe defaults. Structural JSON recovery is
    shared with other tools; irrecoverable terminal arguments become a harmless
    shell message so no guessed command is run.
    """
    if raw_arguments is None:
        raw_arguments = ""
    if not isinstance(raw_arguments, str):
        return _malformed_terminal_fallback(parser)
    if not raw_arguments.strip():
        raw_arguments = '{"command": ""}'
    try:
        arguments, raw_arguments = parse_tool_call_arguments_with_recovery(
            raw_arguments, parser
        )
    except JSONDecodeError:
        return _malformed_terminal_fallback(parser)
    if not arguments and raw_arguments.strip() == "{}":
        arguments["command"] = ""
        raw_arguments = json.dumps(arguments)
    if arguments.get("reset") is True and "command" not in arguments:
        arguments["command"] = ""
        raw_arguments = json.dumps(arguments)
    return arguments, raw_arguments
