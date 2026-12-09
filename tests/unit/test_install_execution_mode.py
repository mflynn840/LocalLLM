"""Filesystem-isolated tests for the OpenHands image installation script."""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.support import REPO_ROOT, load_repo_module


service_dir = REPO_ROOT / "services/openhands"
with patch.object(sys, "path", [str(service_dir), *sys.path]):
    installer = load_repo_module("install_execution_mode_tests", "services", "openhands", "install-execution-mode.py")


EDITOR_BEFORE = '''            # Preserve the original file's permission bits when it already exists.
            if path.exists():
                os.chmod(tmp_path, os.stat(path).st_mode & 0o7777)
            Path.replace(tmp_path, path)
if command == "create" and path.exists():
    if path.is_dir():
        raise EditorToolParameterInvalidError(
            "path",
            str(path),
            f"Path is an existing directory: {path}",
        )
'''


# Exact condenser method from the pinned Canvas 1.43.0 image. The source-patch
# hash intentionally fails closed when that upstream method changes.
LOCAL_CONVERSATION_METHOD = '''    def _condenser_for_switched_llm(
        self,
        current_llm: LLM,
        new_llm: LLM,
    ) -> CondenserBase | None:
        condenser = self.agent.condenser
        if not isinstance(condenser, LLMSummarizingCondenser):
            return condenser

        current_config = current_llm.model_dump(
            mode="json",
            context=client_context("plaintext"),
            exclude={"usage_id"},
        )
        condenser_config = condenser.llm.model_dump(
            mode="json",
            context=client_context("plaintext"),
            exclude={"usage_id"},
        )
        if condenser_config != current_config:
            return condenser

        condenser_llm = new_llm.model_copy(
            update={"usage_id": condenser.llm.usage_id},
        )
        return condenser.model_copy(update={"llm": condenser_llm})
'''


class InstallExecutionModeTests(unittest.TestCase):
    @staticmethod
    def prepare_tree(
        root: Path,
        editor_source=EDITOR_BEFORE,
        env_source='        "SESSION_API_KEY",\n',
        agent_source=None,
    ):
        site, app = root / "site" / "openhands", root / "app"
        for path in (
            site / "agent_server", site / "tools/file_editor", site / "tools/terminal",
            site / "sdk/agent", site / "sdk/utils", site / "sdk/llm/utils",
            site / "sdk/conversation/impl", site / "sdk/conversation",
            app / "frontend",
        ):
            path.mkdir(parents=True, exist_ok=True)
        (site / "agent_server/launch.py").write_text("original launch")
        (site / "agent_server/event_service.py").write_text(
            "class EventService:\n"
            "    async def run(\n"
            "        self,\n"
            "    ):\n"
            "        async with self._run_lock:\n"
            "            async def _run_and_publish():\n"
            "                try:\n"
            "                    pass\n"
            "                finally:\n"
            "                    if self._run_task is None:\n"
            "                        self._run_task = None\n"
            "            # Create task but don't await it - runs in background\n"
            "            self._run_task = object()\n\n"
            "    async def close(self):\n"
            "        if self._conversation:\n"
            "            await self.run_state_op(self._conversation.close)\n"
        )
        (site / "agent_server/conversation_router.py").write_text(
            '@conversation_router.patch(\n'
            '    "/{conversation_id}", responses=error_responses({NotFound: "Item not found"})\n'
            ')\n'
            'async def update_conversation():\n    pass\n'
        )
        (app / "entrypoint.sh").write_text("original entrypoint")
        (site / "tools/file_editor/editor.py").write_text(editor_source)
        (site / "tools/terminal/definition.py").write_text(
            "class TerminalAction(Action):\n"
            "    command: str = Field(\n"
            "        description='The shell command to execute.'\n"
            "    )\n"
        )
        (site / "tools/terminal/impl.py").write_text(
            "class TerminalExecutor:\n"
            "    def reset(self):\n"
            "        return SubprocessTerminal(\n"
            "            no_change_timeout_seconds=original_no_change_timeout,\n"
            "            terminal_type=None,\n"
            "            shell_path=self.shell_path,\n"
            "        )\n"
        )
        if agent_source is None:
            agent_source = (
                "from __future__ import annotations\n"
                "class Agent:\n"
                "    def _get_action_event(self):\n"
                "        try:\n"
                "            arguments = parse_tool_call_arguments(tool_call.arguments)\n"
                "        except Exception:\n"
                "            return None\n"
            )
        (site / "sdk/agent/agent.py").write_text(agent_source)
        (site / "sdk/utils/command.py").write_text(env_source)
        (site / "sdk/llm/utils/model_features.py").write_text(
            '_MODEL_CAPABILITIES: tuple[tuple[str, dict[str, bool | str]], ...] = (\n'
            '    ("claude-*", {}),\n'
            ')\n'
        )
        (site / "sdk/conversation/impl/local_conversation.py").write_text(
            "class LocalConversation:\n"
            + '''
    def _check_stuck_or_nudge(self) -> bool:
        if not self._stuck_detector:
            return False
        nudge = self._stuck_detector.get_action_error_nudge()
        return nudge is not None
'''
            + LOCAL_CONVERSATION_METHOD
            + "\n    def _reject_llm_switch_on_acp(self):\n        pass\n"
        )
        (site / "sdk/conversation/stuck_detector.py").write_text(
            "class StuckDetector:\n"
            "    def _event_eq(self, event1, event2):\n"
            "        return event1 == event2\n\n"
            "    def _is_stuck_repeating_action_observation(self, last_actions, last_observations):\n"
            "        return False\n"
        )
        index = app / "frontend/index.html"
        index.write_text("<!doctype html><head></head>")
        return site, app, index

    def run_installer(self, site, app, index=None):
        output = io.StringIO()
        with patch.object(installer, "SITE", site), patch.object(installer, "APP", app), \
             patch.object(installer, "patch_launch_source", return_value="patched launch"), \
             patch.object(installer, "patch_entrypoint", return_value="patched entrypoint"), \
             contextlib.redirect_stdout(output):
            installer.main()
        return output.getvalue()

    def test_installs_patches_shared_files_frontend_assets_and_secret_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            site, app, index = self.prepare_tree(Path(tmp))
            output = self.run_installer(site, app)
            self.assertEqual((site / "agent_server/launch.py").read_text(), "patched launch")
            self.assertEqual((app / "entrypoint.sh").read_text(), "patched entrypoint")
            editor = (site / "tools/file_editor/editor.py").read_text()
            self.assertIn("parent_stat = path.parent.stat()", editor)
            self.assertIn("create_directory or mkdir -p", editor)
            env_source = (site / "sdk/utils/command.py").read_text()
            for key in ("LLM_API_KEY", "WEB_LOADER_API_KEY", "WEBUI_ADMIN_PASSWORD", "SENTRY_ACCESS_TOKEN"):
                self.assertIn(f'"{key}"', env_source)
            self.assertIn("local-execution-mode.css", index.read_text())
            self.assertIn("local-model-selector.js", index.read_text())
            self.assertTrue((site / "agent_server/local_execution.py").is_file())
            self.assertTrue((site / "agent_server/workspace_switch.py").is_file())
            self.assertIn(
                "/{conversation_id}/switch_workspace",
                (site / "agent_server/conversation_router.py").read_text(),
            )
            self.assertTrue((site / "agent_server/prompt_budget.py").is_file())
            event_service = (site / "agent_server/event_service.py").read_text()
            self.assertIn("_suspend_mcp_transports_if_idle", event_service)
            condenser_switch = (site / "sdk/conversation/impl/local_conversation.py").read_text()
            self.assertIn('exclude={"usage_id", "stream", "max_input_tokens"}', condenser_switch)
            self.assertIn('"stream": condenser.llm.stream', condenser_switch)
            self.assertIn("get_action_observation_nudge()", condenser_switch)
            stuck_detector = (site / "sdk/conversation/stuck_detector.py").read_text()
            self.assertIn("install_fuzzy_stuck_detection(StuckDetector)", stuck_detector)
            self.assertTrue((app / "frontend/local-model-selector.js").is_file())
            features = (site / "sdk/llm/utils/model_features.py").read_text()
            self.assertIn(
                '("*qwen4-35b-a3b-heretic*", {"supports_vision": True, "supports_sampling_params": True})',
                features,
            )
            terminal = (site / "tools/terminal/definition.py").read_text()
            self.assertIn("description: str | None = Field(", terminal)
            self.assertIn("executes only the command field", terminal)
            self.assertIn("Always send valid JSON", terminal)
            self.assertIn("Do not send Python dict syntax or XML tags", terminal)
            agent = (site / "sdk/agent/agent.py").read_text()
            compile(agent, str(site / "sdk/agent/agent.py"), "exec")
            self.assertIn("parse_terminal_tool_arguments", agent)
            self.assertIn("parse_tool_call_arguments_with_recovery", agent)
            self.assertIn('requested_tool_name in {"terminal", "TerminalTool"}', agent)
            self.assertTrue((site / "sdk/agent/tool_call_args.py").is_file())
            terminal_args = (site / "sdk/agent/terminal_tool_args.py").read_text()
            self.assertIn('arguments.get("reset") is True', terminal_args)
            generic_args = (site / "sdk/agent/tool_call_args.py").read_text()
            self.assertIn("ast.literal_eval", generic_args)
            self.assertIn("Installed OpenHands", output)

    def test_install_is_idempotent_and_adds_only_a_missing_model_selector(self):
        with tempfile.TemporaryDirectory() as tmp:
            site, app, index = self.prepare_tree(Path(tmp))
            index.write_text('<head><script defer src="/canvas/local-execution-mode.js"></script></head>')
            self.run_installer(site, app)
            text = index.read_text()
            self.assertEqual(text.count("local-execution-mode.js"), 1)
            self.assertEqual(text.count("local-model-selector.js"), 1)
            updated = (site / "tools/file_editor/editor.py").read_text()
            features = (site / "sdk/llm/utils/model_features.py").read_text()
            terminal = (site / "tools/terminal/definition.py").read_text()
            agent = (site / "sdk/agent/agent.py").read_text()
            terminal_args = (site / "sdk/agent/terminal_tool_args.py").read_text()
            self.run_installer(site, app)
            self.assertEqual((site / "tools/file_editor/editor.py").read_text(), updated)
            self.assertEqual((site / "sdk/llm/utils/model_features.py").read_text(), features)
            self.assertEqual((site / "tools/terminal/definition.py").read_text(), terminal)
            self.assertEqual((site / "sdk/agent/agent.py").read_text(), agent)
            self.assertEqual((site / "sdk/agent/terminal_tool_args.py").read_text(), terminal_args)

    def test_install_rejects_unknown_editor_layout_and_environment_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            site, app, _ = self.prepare_tree(root, editor_source="unsupported editor")
            with patch.object(installer, "SITE", site), patch.object(installer, "APP", app), \
                 patch.object(installer, "patch_launch_source", return_value="launch"), \
                 patch.object(installer, "patch_entrypoint", return_value="entrypoint"), \
                 self.assertRaisesRegex(SystemExit, "Unsupported OpenHands FileEditor"):
                installer.main()

        with tempfile.TemporaryDirectory() as tmp:
            site, app, _ = self.prepare_tree(Path(tmp), env_source="unsupported allowlist")
            with patch.object(installer, "SITE", site), patch.object(installer, "APP", app), \
                 patch.object(installer, "patch_launch_source", return_value="launch"), \
                 patch.object(installer, "patch_entrypoint", return_value="entrypoint"), \
                 self.assertRaisesRegex(SystemExit, "Unsupported OpenHands sanitized environment"):
                installer.main()

        with tempfile.TemporaryDirectory() as tmp:
            site, app, _ = self.prepare_tree(Path(tmp))
            (site / "tools/terminal/definition.py").write_text("unsupported terminal schema")
            with patch.object(installer, "SITE", site), patch.object(installer, "APP", app), \
                 patch.object(installer, "patch_launch_source", return_value="launch"), \
                 patch.object(installer, "patch_entrypoint", return_value="entrypoint"), \
                 self.assertRaisesRegex(SystemExit, "Unsupported OpenHands TerminalAction"):
                installer.main()

        with tempfile.TemporaryDirectory() as tmp:
            site, app, _ = self.prepare_tree(Path(tmp))
            (site / "sdk/agent/agent.py").write_text("unsupported parser layout")
            with patch.object(installer, "SITE", site), patch.object(installer, "APP", app), \
                 patch.object(installer, "patch_launch_source", return_value="launch"), \
                 patch.object(installer, "patch_entrypoint", return_value="entrypoint"), \
                 self.assertRaisesRegex(SystemExit, "Unsupported OpenHands SDK tool-argument parser"):
                installer.main()

    def test_patches_sdk_parser_layout_with_preparsed_raw_arguments(self):
        sdk_parser_layout = (
            "from __future__ import annotations\n"
            "class Agent:\n"
            "    def _get_action_event(self):\n"
            "        try:\n"
            "            raw_arguments = tool_call.arguments\n"
            "            if (\n"
            '                requested_tool_name in {"terminal", "TerminalTool"}\n'
            "                and not raw_arguments.strip()\n"
            "            ):\n"
            '                raw_arguments = \'{"command": ""}\'\n'
            '                tool_call = tool_call.model_copy(update={"arguments": raw_arguments})\n'
            "            arguments = parse_tool_call_arguments(raw_arguments)\n"
            "        except Exception:\n"
            "            return None\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            site, app, _ = self.prepare_tree(Path(tmp), agent_source=sdk_parser_layout)
            self.run_installer(site, app)
            agent = (site / "sdk/agent/agent.py").read_text()
            compile(agent, str(site / "sdk/agent/agent.py"), "exec")
            self.assertIn("parse_terminal_tool_arguments", agent)
            self.assertIn('requested_tool_name in {"terminal", "TerminalTool"}', agent)
            self.assertIn("parse_tool_call_arguments_with_recovery", agent)


if __name__ == "__main__":
    unittest.main()
