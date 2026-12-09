"""Prompt and response budgets remain inside the selected model context."""

from tests.support import load_repo_module


budget = load_repo_module(
    "openhands_prompt_budget_tests", "services", "openhands", "prompt_budget.py",
)


def test_default_ledger_fits_the_32k_context_before_the_user_request():
    assert budget.default_ledger_fits(32_768)
    assert not budget.default_ledger_fits(24_000)


def test_context_budget_reserves_output_and_triggers_condenser_before_full_input():
    resolved = budget.resolve_context_budget(32_768, 4_096)
    assert resolved == {
        "context_tokens": 32_768,
        "input_tokens": 28_672,
        "output_reserve_tokens": 4_096,
        "condenser_trigger_tokens": 22_937,
    }


def test_small_context_clamps_the_response_reserve_to_half():
    resolved = budget.resolve_context_budget(8_192, 8_000)
    assert resolved["input_tokens"] == 4_096
    assert resolved["output_reserve_tokens"] == 4_096
    assert resolved["condenser_trigger_tokens"] == 3_276


def test_default_profile_pins_core_tools_and_keeps_subagents_opt_in():
    from pathlib import Path

    script = (Path(__file__).resolve().parents[2] /
              "scripts/openhands/configure-openhands-defaults.sh").read_text(encoding="utf-8")
    core_tools = script.split("core_profile_tools = [", 1)[1].split("]", 1)[0]
    assert all(f'{{"name": "{name}"}}' in core_tools for name in (
        "terminal", "file_editor", "task_tracker", "switch_llm",
    ))
    assert 'extra_tools=("task_tool_set",)' in script
    assert "remove_task_tool(default_agent_profile)" in script
    assert "opt-in Delegating-Engineer profile exposes that tool" in script
    assert "task_tool_set" not in core_tools
    assert "browser_tool_set" not in core_tools
