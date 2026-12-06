"""Bounded recovery for common malformed model-generated tool arguments."""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Callable
from json import JSONDecodeError
from typing import Any


MAX_TOOL_ARGUMENT_CHARS = 1_000_000


def _contains_another_json_value(text: str) -> bool:
    """Return true when trailing text starts another complete JSON value."""
    if not text:
        return False
    try:
        json.JSONDecoder().raw_decode(text)
    except JSONDecodeError:
        return False
    return True


def _recover_argument_object(raw_arguments: str) -> dict[str, Any] | None:
    """Recover only a single, unambiguous JSON/Python object.

    Supported repairs are deliberately structural: a valid object followed by
    non-JSON chatter, or an otherwise valid key/value object missing its outer
    braces. No values are guessed or synthesized.
    """
    text = raw_arguments.strip()
    if not text:
        return None

    decoder = json.JSONDecoder()
    try:
        value, end = decoder.raw_decode(text)
    except JSONDecodeError:
        value, end = None, 0
    if isinstance(value, dict):
        trailing = text[end:].strip()
        if not _contains_another_json_value(trailing):
            return value
        return None

    # Some local models omit just the enclosing braces, yielding e.g.
    # '"image": "preview.png", "user_prompt": "inspect this"'.
    if isinstance(value, str) and text[end:].lstrip().startswith(":"):
        try:
            wrapped, wrapped_end = decoder.raw_decode("{" + text + "}")
        except JSONDecodeError:
            return None
        if isinstance(wrapped, dict) and not _contains_another_json_value(
            ("{" + text + "}")[wrapped_end:].strip()
        ):
            return wrapped

    # A few adapters decorate a valid object with a short label or function
    # closing tag. Accept only the known envelope words and one JSON object.
    match = re.match(r"^(?:tool\s+)?(?:arguments|parameters)\s*:\s*", text, re.I)
    if match:
        body = text[match.end():]
        try:
            wrapped, wrapped_end = decoder.raw_decode(body)
        except JSONDecodeError:
            return None
        suffix = body[wrapped_end:].strip()
        if isinstance(wrapped, dict) and suffix.lower() in {
            "", "</function>", "</tool_call>", "</arguments>",
        }:
            return wrapped
    return None


def parse_tool_call_arguments_with_recovery(
    raw_arguments: str,
    parser: Callable[[str], dict[str, Any]],
) -> tuple[dict[str, Any], str]:
    """Parse standard JSON, then repair only bounded, lossless object forms.

    The helper never invents tool parameters. If the payload is empty,
    truncated, ambiguous, too large, or otherwise unrecoverable, it raises the
    original JSON error so the SDK can report a retryable tool-call failure.
    """
    if not isinstance(raw_arguments, str):
        raise JSONDecodeError("Tool arguments must be a JSON string", "", 0)

    try:
        return parser(raw_arguments), raw_arguments
    except JSONDecodeError as error:
        parse_error = error
        if len(raw_arguments) > MAX_TOOL_ARGUMENT_CHARS:
            raise parse_error

    try:
        literal = ast.literal_eval(raw_arguments)
    except (SyntaxError, ValueError, TypeError, RecursionError, MemoryError):
        literal = None
    if isinstance(literal, dict):
        try:
            normalized = json.dumps(literal, ensure_ascii=False)
            return parser(normalized), normalized
        except (TypeError, ValueError, JSONDecodeError):
            pass

    recovered = _recover_argument_object(raw_arguments)
    if recovered is None:
        raise parse_error

    normalized = json.dumps(recovered, ensure_ascii=False)
    return parser(normalized), normalized
