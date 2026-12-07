"""Shared context budget for a selected input window and response reserve."""

from __future__ import annotations

DEFAULT_CONTEXT_TOKENS = 32_768
DEFAULT_OUTPUT_RESERVE_TOKENS = 4_096
DEFAULT_BASE_PROMPT_BUDGET_TOKENS = 13_107
DEFAULT_USER_REQUEST_BUDGET_TOKENS = 3_276
DEFAULT_TOOL_OUTPUT_BUDGET_TOKENS = 8_000
DEFAULT_TOOL_OUTPUT_BUDGET_BYTES = 8_000
CONDENSER_THRESHOLD_PERCENT = 80


def resolve_context_budget(context_tokens: int, output_reserve_tokens: int = DEFAULT_OUTPUT_RESERVE_TOKENS):
    """Return the input ceiling, output reserve, and condenser trigger.

    The selected model context includes both input and generated output. Keep
    at least half of an unusually small context available for input; the
    default 32k route reserves 4k tokens for one response.
    """
    context_tokens = int(context_tokens)
    output_reserve_tokens = int(output_reserve_tokens)
    if context_tokens < 8_192:
        raise ValueError("Model context must be at least 8192 tokens")
    if output_reserve_tokens < 1:
        raise ValueError("Output reserve must be positive")
    reserve = min(output_reserve_tokens, context_tokens // 2)
    input_limit = context_tokens - reserve
    condenser_limit = input_limit * CONDENSER_THRESHOLD_PERCENT // 100
    return {
        "context_tokens": context_tokens,
        "input_tokens": input_limit,
        "output_reserve_tokens": reserve,
        "condenser_trigger_tokens": condenser_limit,
    }


def default_ledger_fits(context_tokens: int = DEFAULT_CONTEXT_TOKENS) -> bool:
    """Check the documented baseline, initial request, one tool result, and reply reserve."""
    budget = (
        DEFAULT_BASE_PROMPT_BUDGET_TOKENS
        + DEFAULT_USER_REQUEST_BUDGET_TOKENS
        + DEFAULT_TOOL_OUTPUT_BUDGET_TOKENS
        + DEFAULT_OUTPUT_RESERVE_TOKENS
    )
    return budget <= context_tokens
