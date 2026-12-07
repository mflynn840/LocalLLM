"""Exercise safe launch routing and the pinned SDK's local sub-agent path."""

from __future__ import annotations

import os
import shutil
import threading
import tempfile
import unittest
import uuid
from pathlib import Path
from typing import ClassVar
from types import SimpleNamespace
from unittest.mock import patch

from tests.support import REPO_ROOT

try:
    from openhands.agent_server import local_execution
    from openhands.sdk import Agent, Conversation, LLM, Tool
    from openhands.sdk.event import ActionEvent
    from openhands.sdk.launch import ResolvedLaunch
    from openhands.sdk.llm import Message, MessageToolCall, TextContent
    from openhands.sdk.mcp import MCPServer
    from openhands.sdk.settings.model import OpenHandsAgentSettings
    from openhands.sdk.subagent import register_agent_if_absent
    from openhands.sdk.subagent import AgentDefinition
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
            existing_definitions = [
                definition.model_copy(update={"level": "user"})
                for definition in load_agents_from_dir(target)
            ]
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

    def test_qwen_children_use_their_own_supported_context_window(self):
        from openhands.agent_server.async_subagents import qwen_subagent_llm

        parent_llm = LLM(
            model="litellm_proxy/openhands-qwen4-35b-a3b-heretic-qQ4_K_M-ctx200000",
            max_input_tokens=195904,
            max_output_tokens=4096,
        )
        with patch.dict(os.environ, {
            "CONTEXT_SIZE": "250000",
            "OPENHANDS_MODEL_CONTEXT_MAX": "250000",
            "OPENHANDS_QWEN4_CONTEXT_MAX": "250000",
            "OPENHANDS_SUBAGENT_CONTEXT": "100000",
            "OPENHANDS_OUTPUT_RESERVE_TOKENS": "4096",
        }):
            child_llm = qwen_subagent_llm(parent_llm)

        self.assertIsNot(child_llm, parent_llm)
        self.assertEqual(
            child_llm.model,
            "litellm_proxy/openhands-qwen4-35b-a3b-heretic-qQ4_K_M-ctx100000",
        )
        self.assertEqual(child_llm.max_input_tokens, 95904)
        self.assertEqual(child_llm.max_output_tokens, 4096)

    def test_qwen_child_context_fails_clearly_when_no_supported_window_fits(self):
        from openhands.agent_server.async_subagents import qwen_subagent_llm

        parent_llm = LLM(
            model="litellm_proxy/openhands-qwen4-35b-a3b-heretic-qQ4_K_M-ctx200000",
            max_input_tokens=195904,
            max_output_tokens=4096,
        )
        with patch.dict(os.environ, {
            "CONTEXT_SIZE": "4096",
            "OPENHANDS_MODEL_CONTEXT_MAX": "4096",
            "OPENHANDS_QWEN4_CONTEXT_MAX": "4096",
            "OPENHANDS_SUBAGENT_CONTEXT": "100000",
        }), self.assertRaisesRegex(ValueError, "minimum supported child window is 16,384"):
            qwen_subagent_llm(parent_llm)

    def test_task_tool_runs_six_background_children_and_polls_results(self):
        from openhands.agent_server.async_subagents import (
            TaskPollObservation,
            register_async_task_toolset,
        )

        child_count = 6
        gate = threading.Barrier(child_count)

        class ConcurrentChildLLM(TestLLM):
            _gate: ClassVar[threading.Barrier] = gate

            def completion(self, messages, tools=None, **kwargs):
                self._gate.wait(timeout=10)
                return super().completion(messages=messages, tools=tools, **kwargs)

        names = [f"async-smoke-{uuid.uuid4().hex[:10]}-{index}" for index in range(child_count)]
        for index, name in enumerate(names, start=1):
            definition = AgentDefinition(name=name, description=f"Async smoke child {index}")

            def factory(_parent_llm, index=index):
                child_llm = ConcurrentChildLLM.from_messages([
                    Message(
                        role="assistant",
                        content=[TextContent(text=f"child-result-{index}")],
                    ),
                ])
                return Agent(llm=child_llm, tools=[])

            self.assertTrue(register_agent_if_absent(
                name=name,
                factory_func=factory,
                description=definition,
            ))

        start_calls = [
            MessageToolCall(
                id=f"start-{index}",
                name="task",
                arguments=(
                    f'{{"prompt":"Return child-result-{index} after completing this '
                    f'independent probe.","subagent_type":"{name}",'
                    f'"description":"probe {index}"}}'
                ),
                origin="completion",
            )
            for index, name in enumerate(names, start=1)
        ]
        poll_arguments = (
            '{"task_ids":["task_00000001","task_00000002",'
            '"task_00000003","task_00000004","task_00000005",'
            '"task_00000006"],"wait_seconds":10}'
        )
        scripted_messages = [
            Message(
                role="assistant",
                content=[TextContent(text="Starting six independent checks.")],
                tool_calls=start_calls,
            ),
        ]
        scripted_messages.extend(
            Message(
                role="assistant",
                content=[TextContent(text=f"Polling child tasks, pass {index}.")],
                tool_calls=[MessageToolCall(
                    id=f"poll-six-children-{index}",
                    name="task_poll",
                    arguments=poll_arguments,
                    origin="completion",
                )],
            )
            for index in range(1, child_count + 1)
        )
        scripted_messages.append(
            Message(
                role="assistant",
                content=[TextContent(text="All six child checks completed and were collected.")],
            )
        )
        llm = TestLLM.from_messages(scripted_messages)

        register_builtins_agents()
        register_async_task_toolset()
        with tempfile.TemporaryDirectory(prefix="openhands-subagent-async-") as workspace:
            conversation = Conversation(
                Agent(
                    llm=llm,
                    tools=[Tool(name="task_tool_set")],
                    tool_concurrency_limit=1,
                ),
                workspace=workspace,
                max_iteration_per_run=12,
            )
            try:
                conversation.send_message(
                    "Start these six independent probes in the background, then poll all task IDs "
                    "until every child completes and report the results."
                )
                conversation.run()

                task_starts = [
                    event.observation
                    for event in conversation.state.events
                    if isinstance(getattr(event, "observation", None), TaskObservation)
                ]
                poll_results = [
                    event.observation
                    for event in conversation.state.events
                    if isinstance(getattr(event, "observation", None), TaskPollObservation)
                ]
                self.assertEqual(len(task_starts), child_count)
                self.assertEqual({item.status for item in task_starts}, {"running"})
                self.assertEqual(len({item.task_id for item in task_starts}), child_count)
                self.assertEqual(len(poll_results), child_count)
                self.assertEqual(len(poll_results[-1].tasks), child_count)
                self.assertEqual({item.status for item in poll_results[-1].tasks}, {"completed"})
                self.assertEqual(
                    {item.result for item in poll_results[-1].tasks},
                    {f"child-result-{index}" for index in range(1, child_count + 1)},
                )
                action_events = [
                    event for event in conversation.state.events
                    if isinstance(event, ActionEvent) and event.tool_name == "task"
                ]
                self.assertEqual(len(action_events), child_count)
            finally:
                conversation.close()


if __name__ == "__main__":
    unittest.main()
