from __future__ import annotations

import json
import unittest

from tests.support import load_repo_module


terminal_args = load_repo_module("terminal_tool_args", "services", "openhands", "terminal_tool_args.py")


class TerminalToolArgumentTests(unittest.TestCase):
    def test_empty_and_reset_only_arguments_get_a_required_command(self):
        empty, empty_raw = terminal_args.parse_terminal_tool_arguments("", json.loads)
        reset, reset_raw = terminal_args.parse_terminal_tool_arguments('{"reset": true}', json.loads)

        self.assertEqual(empty, {"command": ""})
        self.assertEqual(json.loads(empty_raw), empty)
        self.assertEqual(reset, {"reset": True, "command": ""})
        self.assertEqual(json.loads(reset_raw), reset)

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

        with self.assertRaises(json.JSONDecodeError):
            terminal_args.parse_terminal_tool_arguments(
                'Other data: {"items":[1,2]}', json.loads
            )

    def test_valid_commands_are_preserved_and_unrecoverable_json_stays_an_error(self):
        parsed, normalized = terminal_args.parse_terminal_tool_arguments(
            '{"command": "printf ok", "reset": false}', json.loads
        )
        self.assertEqual(parsed, {"command": "printf ok", "reset": False})
        self.assertEqual(normalized, '{"command": "printf ok", "reset": false}')
        with self.assertRaises(json.JSONDecodeError):
            terminal_args.parse_terminal_tool_arguments("{not valid", json.loads)


if __name__ == "__main__":
    unittest.main()
