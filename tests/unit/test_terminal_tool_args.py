from __future__ import annotations

import json
import unittest

from tests.support import load_repo_module


load_repo_module("tool_call_args", "services", "openhands", "tool_call_args.py")
terminal_args = load_repo_module("terminal_tool_args", "services", "openhands", "terminal_tool_args.py")


class TerminalToolArgumentTests(unittest.TestCase):
    def test_empty_and_reset_only_arguments_get_a_required_command(self):
        empty, empty_raw = terminal_args.parse_terminal_tool_arguments("", json.loads)
        reset, reset_raw = terminal_args.parse_terminal_tool_arguments('{"reset": true}', json.loads)
        empty_object, empty_object_raw = terminal_args.parse_terminal_tool_arguments("{}", json.loads)

        self.assertEqual(empty, {"command": ""})
        self.assertEqual(json.loads(empty_raw), empty)
        self.assertEqual(reset, {"reset": True, "command": ""})
        self.assertEqual(json.loads(reset_raw), reset)
        self.assertEqual(empty_object, {"command": ""})
        self.assertEqual(json.loads(empty_object_raw), empty_object)

    def test_safe_python_dict_literal_is_recovered_for_terminal_only(self):
        parsed, normalized = terminal_args.parse_terminal_tool_arguments(
            "{'reset': True}", json.loads
        )

        self.assertEqual(parsed, {"reset": True, "command": ""})
        self.assertEqual(json.loads(normalized), parsed)

    def test_wrapped_terminal_json_is_recovered_without_accepting_other_objects(self):
        parsed, normalized = terminal_args.parse_terminal_tool_arguments(
            'Tool arguments: {"command":"pwd"}</function>', json.loads
        )
        self.assertEqual(parsed, {"command": "pwd"})
        self.assertEqual(json.loads(normalized), parsed)

        unrelated, _ = terminal_args.parse_terminal_tool_arguments(
            'Other data: {"items":[1,2]}', json.loads
        )
        self.assertIn("no requested command was run", unrelated["command"])

    def test_valid_commands_are_preserved_and_unrecoverable_json_gets_safe_retry_feedback(self):
        parsed, normalized = terminal_args.parse_terminal_tool_arguments(
            '{"command": "printf ok", "reset": false}', json.loads
        )
        self.assertEqual(parsed, {"command": "printf ok", "reset": False})
        self.assertEqual(normalized, '{"command": "printf ok", "reset": false}')
        malformed, malformed_raw = terminal_args.parse_terminal_tool_arguments("{not valid", json.loads)
        self.assertIn("no requested command was run", malformed["command"])
        self.assertIn("valid JSON", malformed["command"])
        self.assertEqual(json.loads(malformed_raw), malformed)

        non_string, _ = terminal_args.parse_terminal_tool_arguments(None, json.loads)
        self.assertEqual(non_string, {"command": ""})


if __name__ == "__main__":
    unittest.main()
