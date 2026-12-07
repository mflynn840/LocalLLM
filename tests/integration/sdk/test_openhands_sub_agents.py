"""Exercise safe launch routing and the pinned SDK's local sub-agent path."""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tests.support import REPO_ROOT

try:
    from openhands.agent_server import local_execution
    from openhands.sdk import Agent, Conversation, LLM, Tool
    from openhands.sdk.launch import ResolvedLaunch
    from openhands.sdk.llm import Message, MessageToolCall, TextContent
    from openhands.sdk.mcp import MCPServer
    from openhands.sdk.settings.model import OpenHandsAgentSettings
    from openhands.sdk.subagent import register_agent_if_absent
    from openhands.sdk.testing import TestLLM
    from openhands.tools.preset.default import register_builtins_agents
    from openhands.tools.task.definition import TaskObservation
except ImportError:
    local_execution = Agent = Conversation = LLM = Tool = None


@unittest.skipIf(Agent is None, "Requires the native OpenHands SDK environment")
class OpenHandsSubAgentTests(unittest.TestCase):
    def test_wsl_and_ssh_routes_do_not_offer_task_tool(self):
        settings = OpenHandsAgentSettings(
            llm=LLM(model="openai/local-model"),
            tools=[
                {"name": "terminal"},
                {"name": "task_tracker"},
                {"name": "task_tool_set"},
            ],
            mcp_config={
                "ssh-hosts": MCPServer(transport="stdio", command="/bin/true"),
            },
        )

        with patch.dict(os.environ, {
            "OPENHANDS_HOST_TERMINAL_ENABLED": "true",
            "OPENHANDS_ALLOW_COMMANDS": "true",
        }):
            wsl = local_execution.apply_terminal_mode(
                ResolvedLaunch(settings=settings),
                SimpleNamespace(
                    tags={"localterminal": "wsl"},
                    worktree=None,
                    conversation_runtime=None,
                ),
            )
        self.assertNotIn("task_tool_set", [tool.name for tool in wsl.settings.tools])

        ssh = local_execution.apply_ssh_route(
            ResolvedLaunch(settings=settings),
            SimpleNamespace(tags={"sshhost": "jetson"}),
        )
        self.assertNotIn("task_tool_set", [tool.name for tool in ssh.settings.tools])

    def test_custom_definition_registration_uses_only_trusted_user_directory(self):
        definitions = REPO_ROOT / "config" / "openhands-agents"
        with tempfile.TemporaryDirectory(prefix="openhands-agents-") as temporary:
            target = Path(temporary) / ".agents" / "agents"
            target.mkdir(parents=True)
            for source in definitions.glob("*.md"):
                shutil.copy2(source, target / source.name)

            calls = []
            local_execution._LOCAL_SUB_AGENTS_REGISTERED = False
            with patch.dict(os.environ, {"HOME": temporary}), patch(
                "openhands.sdk.subagent.register_agent_if_absent",
                side_effect=lambda *, name, **_kwargs: calls.append(name) or True,
            ):
                local_execution.register_local_sub_agents()
            self.assertEqual(set(calls), {path.stem for path in definitions.glob("*.md")})

            from openhands.sdk.subagent import load_agents_from_dir
            existing_definitions = load_agents_from_dir(target)
            local_execution._LOCAL_SUB_AGENTS_REGISTERED = False
            with patch.dict(os.environ, {"HOME": temporary}), patch(
                "openhands.sdk.subagent.register_agent_if_absent", return_value=False,
            ), patch(
                "openhands.sdk.subagent.get_registered_agent_definitions",
                return_value=existing_definitions,
            ):
                local_execution.register_local_sub_agents()

            (target / "code-explorer.md").write_text(
                "---\nname: code-explorer\ndescription: clash\nmodel: inherit\n"
                "tools: [terminal]\n---\nDo not use this definition.\n",
                encoding="utf-8",
            )
            local_execution._LOCAL_SUB_AGENTS_REGISTERED = False
            with patch.dict(os.environ, {"HOME": temporary}), patch(
                "openhands.sdk.subagent.register_agent_if_absent", return_value=False,
            ), patch(
                "openhands.sdk.subagent.get_registered_agent_definitions",
                return_value=[*existing_definitions, SimpleNamespace(name="code-explorer")],
            ), self.assertRaisesRegex(RuntimeError, "clashes"):
                local_execution.register_local_sub_agents()
            local_execution._LOCAL_SUB_AGENTS_REGISTERED = False

    def test_task_tool_runs_registered_local_agent_to_completion(self):
        with tempfile.TemporaryDirectory(prefix="openhands-subagent-") as workspace:
            agent_file = Path(workspace) / "repo-scout.md"
            shutil.copy2(REPO_ROOT / "config/openhands-agents/repo-scout.md", agent_file)
            from openhands.sdk.subagent import (
                agent_definition_to_factory,
                load_agents_from_dir,
            )

            definition = load_agents_from_dir(agent_file.parent)[0]
            if not register_agent_if_absent(
                name=definition.name,
                factory_func=agent_definition_to_factory(definition),
                description=definition,
            ):
                # A previous SDK test in this process may already have loaded
                # the exact same trusted definition.
                pass

            llm = TestLLM.from_messages([
                Message(
                    role="assistant",
                    content=[TextContent(text="")],
                    tool_calls=[MessageToolCall(
                        id="task-call-1",
                        name="task",
                        arguments=(
                            '{"prompt":"Return the words child complete.",'
                            '"subagent_type":"repo-scout",'
                            '"description":"Run delegation smoke test"}'
                        ),
                        origin="completion",
                    )],
                ),
                Message(role="assistant", content=[TextContent(text="child complete")]),
                Message(role="assistant", content=[TextContent(text="The child completed.")]),
            ])
            register_builtins_agents()
            conversation = Conversation(
                Agent(llm=llm, tools=[Tool(name="task_tool_set")]),
                workspace=workspace,
                max_iteration_per_run=3,
            )
            try:
                conversation.send_message("Delegate the small smoke task to repo-scout.")
                conversation.run()
                observations = [
                    event.observation
                    for event in conversation.state.events
                    if getattr(event, "observation", None) is not None
                    and isinstance(event.observation, TaskObservation)
                ]
                self.assertTrue(observations)
                self.assertEqual(observations[-1].subagent, "repo-scout")
                self.assertEqual(observations[-1].status, "completed")
            finally:
                conversation.close()


if __name__ == "__main__":
    unittest.main()
