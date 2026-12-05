"""Tests for the local OpenHands/LiteLLM compatibility hook."""

from __future__ import annotations

import asyncio
import json
import sys
import types
import unittest
from unittest.mock import patch

from tests.support import load_repo_module


litellm = types.ModuleType("litellm")
litellm.__path__ = []
integrations = types.ModuleType("litellm.integrations")
integrations.__path__ = []
custom_logger = types.ModuleType("litellm.integrations.custom_logger")


class CustomLogger:
    pass


custom_logger.CustomLogger = CustomLogger
injected = {
    "litellm": litellm,
    "litellm.integrations": integrations,
    "litellm.integrations.custom_logger": custom_logger,
}
previous = {name: sys.modules.get(name) for name in injected}
sys.modules.update(injected)
try:
    hook = load_repo_module("openhands_chat_hook_tests", "config", "openhands_chat.py")
finally:
    for name, module in previous.items():
        if module is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = module


class OpenHandsChatHookTests(unittest.TestCase):
    def test_repeated_search_normalizes_queries_and_stops_at_user_turn(self):
        messages = [
            {"role": "user", "content": "new task"},
            {"role": "assistant", "tool_calls": [
                {"function": {"name": "local-repo-context_repo_search", "arguments": '{"query":"  README   config "}'}},
                {"function": {"name": "local-repo-context_repo_search", "arguments": '{"query":"readme config"}'}},
            ]},
        ]
        self.assertEqual(hook.repeated_search(messages), "local-repo-context_repo_search")
        across_turns = [
            {"role": "assistant", "tool_calls": [{"function": {"name": "local-file-edit_search_files", "arguments": '{"query":"needle"}'}}]},
            {"role": "user", "content": "another turn"},
            {"role": "assistant", "tool_calls": [{"function": {"name": "local-file-edit_search_files", "arguments": '{"query":"needle"}'}}]},
        ]
        self.assertIsNone(hook.repeated_search(across_turns))

    def test_repeated_search_ignores_malformed_irrelevant_and_different_pattern_calls(self):
        messages = [{"role": "assistant", "tool_calls": [
            {"function": {"name": "other_tool", "arguments": '{"query":"q"}'}},
            {"function": {"name": "local-file-edit_search_files", "arguments": "not-json"}},
            {"function": {"name": "local-file-edit_search_files", "arguments": '{"query":"needle","pattern":"*.py"}'}},
            {"function": {"name": "local-file-edit_search_files", "arguments": '{"query":"needle","pattern":"*.md"}'}},
            {"function": {"name": "local-file-edit_search_files", "arguments": '{"query":4}'}},
        ]}]
        self.assertIsNone(hook.repeated_search(messages))
        self.assertIsNone(hook.repeated_search([{"role": "assistant", "tool_calls": [
            {"function": {"name": "local-file-edit_search_files", "arguments": '{"query":""}'}},
        ]}]))

    def test_invalid_tool_arguments_support_text_and_structured_content(self):
        self.assertTrue(hook.invalid_tool_arguments([{"content": "Failed to parse tool call arguments"}]))
        self.assertTrue(hook.invalid_tool_arguments([{"content": [{"type": "text", "text": "Unparseable JSON"}]}]))
        self.assertFalse(hook.invalid_tool_arguments([{"content": None}, {"content": "ordinary response"}]))

    def test_pre_call_hook_leaves_unrelated_models_and_prompts_unchanged(self):
        original = {"model": "remote-model", "messages": [{"role": "system", "content": hook.MARKER}], "tools": []}
        result = asyncio.run(hook.openhands_chat.async_pre_call_hook(None, None, original.copy(), "completion"))
        self.assertEqual(result, original)
        with patch.dict(hook.os.environ, {"LOCAL_MODEL_ALIAS": "other"}):
            result = asyncio.run(hook.openhands_chat.async_pre_call_hook(None, None, {
                "model": "local-model", "messages": [{"role": "system", "content": hook.MARKER}],
            }, "completion"))
        self.assertNotIn("temperature", result)

    def test_pre_call_hook_suppresses_finish_and_repeated_search_and_retries_bad_json(self):
        messages = [
            {"role": "system", "content": hook.MARKER},
            {"role": "assistant", "content": "Failed to parse tool call arguments"},
            {"role": "assistant", "tool_calls": [
                {"function": {"name": "local-repo-context_repo_search", "arguments": '{"query":"needle"}'}},
                {"function": {"name": "local-repo-context_repo_search", "arguments": '{"query":" needle "}'}},
            ]},
        ]
        tools = [{"function": {"name": "finish"}},
                 {"function": {"name": "local-repo-context_repo_search"}},
                 {"function": {"name": "local-file-edit_replace_text"}}]
        data = {"model": "openhands-gpt-oss-20b-ctx32768", "messages": messages, "tools": tools}
        result = asyncio.run(hook.openhands_chat.async_pre_call_hook(None, None, data, "completion"))
        self.assertEqual(result["temperature"], 0.15)
        self.assertEqual(result["reasoning_effort"], "low")
        self.assertEqual([tool["function"]["name"] for tool in result["tools"]], ["local-file-edit_replace_text"])
        self.assertEqual(sum(message.get("role") == "developer" for message in result["messages"]), 2)
        self.assertIn("Retry the same guarded", result["messages"][-2]["content"])

    def test_pre_call_hook_sets_parameters_for_explicit_local_alias_without_tools(self):
        data = {"model": "local-model", "messages": [{"role": "developer", "content": hook.MARKER}], "tools": []}
        with patch.dict(hook.os.environ, {"LOCAL_MODEL_ALIAS": "gpt-oss-20b"}):
            result = asyncio.run(hook.openhands_chat.async_pre_call_hook(None, None, data, "completion"))
        self.assertEqual(result["temperature"], 0.15)
        self.assertEqual(result["reasoning_effort"], "low")
        self.assertEqual(result["tools"], [])


if __name__ == "__main__":
    unittest.main()
