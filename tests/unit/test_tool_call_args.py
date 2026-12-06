from __future__ import annotations

import json
import unittest

from tests.support import load_repo_module


tool_args = load_repo_module("tool_call_args", "services", "openhands", "tool_call_args.py")


class ToolCallArgumentRecoveryTests(unittest.TestCase):
    def test_valid_json_is_unchanged(self):
        raw = '{"code":"print(1)","user_prompt":"inspect"}'
        parsed, normalized = tool_args.parse_tool_call_arguments_with_recovery(raw, json.loads)

        self.assertEqual(parsed, json.loads(raw))
        self.assertEqual(normalized, raw)

    def test_trailing_non_json_after_a_complete_object_is_removed(self):
        parsed, normalized = tool_args.parse_tool_call_arguments_with_recovery(
            '{"code":"print(1)"} stray completion text', json.loads
        )

        self.assertEqual(parsed, {"code": "print(1)"})
        self.assertEqual(json.loads(normalized), parsed)

    def test_missing_outer_braces_are_repaired_without_guessing_values(self):
        parsed, normalized = tool_args.parse_tool_call_arguments_with_recovery(
            '"image": "/tmp/preview.png", "user_prompt": "inspect rear view"',
            json.loads,
        )

        self.assertEqual(
            parsed,
            {"image": "/tmp/preview.png", "user_prompt": "inspect rear view"},
        )
        self.assertEqual(json.loads(normalized), parsed)

    def test_known_argument_envelope_is_recovered(self):
        parsed, normalized = tool_args.parse_tool_call_arguments_with_recovery(
            'Tool arguments: {"command":"pwd"}</function>', json.loads
        )
        self.assertEqual(parsed, {"command": "pwd"})
        self.assertEqual(json.loads(normalized), parsed)

    def test_python_literal_dictionary_is_recovered(self):
        parsed, normalized = tool_args.parse_tool_call_arguments_with_recovery(
            "{'views': ['front', 'rear'], 'enabled': True}", json.loads
        )
        self.assertEqual(parsed, {"views": ["front", "rear"], "enabled": True})
        self.assertEqual(json.loads(normalized), parsed)

    def test_empty_truncated_and_ambiguous_payloads_are_rejected(self):
        for raw in (
            "",
            '{"code":"truncated"',
            '{"code":"first"}{"code":"second"}',
            'prefix {"code":"nested"} suffix',
        ):
            with self.subTest(raw=raw), self.assertRaises(json.JSONDecodeError):
                tool_args.parse_tool_call_arguments_with_recovery(raw, json.loads)


if __name__ == "__main__":
    unittest.main()
