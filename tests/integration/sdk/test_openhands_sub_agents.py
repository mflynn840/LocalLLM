"""Exercise safe launch routing and the pinned SDK's local sub-agent path."""

from __future__ import annotations

import os
import shutil
import threading
import tempfile
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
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
    @staticmethod
    def _fake_async_task_executor(initial_conversation):
        from openhands.agent_server.async_subagents import AsyncTaskExecutor, Task, TaskStatus

        class FakeTaskManager:
            def __init__(self):
                self._tasks_lock = threading.RLock()
                self._tasks = {}
                self.task = None
                self.run_calls = []
                self.closed = False

            def attach_parent(self, _conversation):
                pass

            def _create_task(self, *, subagent_type, description):
                self.task = Task(
                    id=f"queued-{uuid.uuid4().hex}",
                    status=TaskStatus.RUNNING,
                    conversation_id=uuid.uuid4(),
                    conversation=initial_conversation,
                )
                with self._tasks_lock:
                    self._tasks[self.task.id] = self.task
                return self.task

            def _run_task(self, *, task, prompt):
                self.run_calls.append((task.id, prompt))

            def _evict_task(self, task):
                child = task.conversation
                if child is not None:
                    child.pause()
                    child.close()
                with self._tasks_lock:
                    self._tasks[task.id] = task.model_copy(update={"conversation": None})

            def close(self):
                self.closed = True

        manager = FakeTaskManager()
        executor = AsyncTaskExecutor(manager)
        parent = SimpleNamespace(agent=SimpleNamespace(llm=None))
        return executor, manager, parent

    def test_async_task_stop_cancels_child_queued_in_worker_pool(self):
        from openhands.agent_server import async_subagents
        from openhands.agent_server.async_subagents import TaskAction, TaskPollAction, TaskStopAction
        from openhands.tools.preset.default import register_builtins_agents

        register_builtins_agents()
        worker_started = threading.Event()
        release_worker = threading.Event()
        with patch.object(async_subagents, "MAX_ACTIVE_SUBAGENTS", 1):
            executor, manager, parent = self._fake_async_task_executor(None)
        try:
            executor._pool.submit(
                lambda: (worker_started.set(), release_worker.wait(timeout=5))
            )
            self.assertTrue(worker_started.wait(timeout=2))
            started = executor.start(
                TaskAction(
                    prompt="Do not run after cancellation.",
                    subagent_type="general-purpose",
                    description="queued cancellation probe",
                ),
                parent,
            )
            future = executor._task_futures[started.task_id]
            self.assertFalse(future.running())

            stopped = executor.stop(TaskStopAction(task_id=started.task_id))

            self.assertEqual(stopped.status, "stopped")
            self.assertTrue(future.cancelled())
            self.assertEqual(manager.run_calls, [])
            polled = executor.poll(TaskPollAction(task_ids=[started.task_id]))
            self.assertEqual(polled.tasks[0].status, "stopped")
        finally:
            release_worker.set()
            executor.close()

    def test_async_task_retry_description_reuses_existing_child_id(self):
        from openhands.agent_server.async_subagents import AsyncTaskExecutor, TaskAction
        from openhands.tools.preset.default import register_builtins_agents

        register_builtins_agents()
        executor, manager, parent = self._fake_async_task_executor(None)
        try:
            first = executor.start(
                TaskAction(
                    prompt="Read the configured quantization and report evidence.",
                    subagent_type="general-purpose",
                    description="Qwen settings scan",
                ),
                parent,
            )
            duplicate = executor.start(
                TaskAction(
                    prompt="Repeat the Qwen settings scan and report evidence.",
                    subagent_type="general-purpose",
                    description="Qwen settings scan retry 2",
                ),
                parent,
            )

            self.assertEqual(duplicate.task_id, first.task_id)
            self.assertEqual(duplicate.status, "running")
            self.assertIn("Do not start it again", duplicate.text)
            self.assertEqual(len(manager._tasks), 1)
        finally:
            executor.close()

    def test_async_task_stop_during_child_construction_interrupts_before_run(self):
        from openhands.agent_server import async_subagents
        from openhands.agent_server.async_subagents import TaskAction, TaskPollAction, TaskStopAction
        from openhands.tools.preset.default import register_builtins_agents

        class ChildConversation:
            def __init__(self):
                self.interrupt_count = 0
                self.paused = False
                self.closed = False

            def interrupt(self):
                self.interrupt_count += 1

            def pause(self):
                self.paused = True

            def close(self):
                self.closed = True

        register_builtins_agents()
        with patch.object(async_subagents, "MAX_ACTIVE_SUBAGENTS", 1):
            executor, manager, parent = self._fake_async_task_executor(None)
        try:
            started = executor.start(
                TaskAction(
                    prompt="Do not run after cancellation.",
                    subagent_type="general-purpose",
                    description="construction race probe",
                ),
                parent,
            )
            future = executor._task_futures[started.task_id]

            # Hold the executor lock so the worker is running but cannot pass
            # its pre-run cancellation check. Simulate TaskManager attaching
            # the child immediately after stop wins the race.
            with executor._condition:
                deadline = time.monotonic() + 2
                while not future.running() and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertTrue(future.running())
                stopped = executor.stop(TaskStopAction(task_id=started.task_id))
                self.assertEqual(stopped.status, "running")
                child = ChildConversation()
                manager.task.conversation = child

            polled = executor.poll(
                TaskPollAction(task_ids=[started.task_id], wait_seconds=2)
            )

            self.assertEqual(polled.tasks[0].status, "stopped")
            self.assertEqual(child.interrupt_count, 1)
            self.assertEqual(manager.run_calls, [])
            self.assertTrue(child.closed)
        finally:
            executor.close()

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
            try:
                with patch.dict(os.environ, {"HOME": temporary}), patch(
                    "openhands.sdk.subagent.register_agent_if_absent",
                    side_effect=lambda *, name, **_kwargs: calls.append(name) or True,
                ):
                    local_execution.register_local_sub_agents()
                self.assertEqual(set(calls), {path.stem for path in definitions.glob("*.md")})

                from openhands.sdk.subagent import load_agents_from_dir
                existing_definitions = list(load_agents_from_dir(target))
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
            finally:
                local_execution._LOCAL_SUB_AGENTS_REGISTERED = False

    def test_concurrent_launches_register_local_agents_once(self):
        definitions = REPO_ROOT / "config" / "openhands-agents"
        with tempfile.TemporaryDirectory(prefix="openhands-agents-race-") as temporary:
            target = Path(temporary) / ".agents" / "agents"
            target.mkdir(parents=True)
            for source in definitions.glob("*.md"):
                shutil.copy2(source, target / source.name)

            calls = []
            local_execution._LOCAL_SUB_AGENTS_REGISTERED = False
            barrier = threading.Barrier(6)
            try:
                with patch.dict(os.environ, {"HOME": temporary}), patch(
                    "openhands.sdk.subagent.register_agent_if_absent",
                    side_effect=lambda *, name, **_kwargs: calls.append(name) or True,
                ):
                    def register_after_barrier():
                        barrier.wait(timeout=5)
                        local_execution.register_local_sub_agents()

                    with ThreadPoolExecutor(max_workers=6) as pool:
                        futures = [pool.submit(register_after_barrier) for _ in range(6)]
                        for future in futures:
                            future.result(timeout=10)

                self.assertEqual(set(calls), {path.stem for path in definitions.glob("*.md")})
                self.assertEqual(len(calls), len(list(definitions.glob("*.md"))))
            finally:
                local_execution._LOCAL_SUB_AGENTS_REGISTERED = False

    def test_async_batching_allows_six_children_behind_one_model_slot(self):
        from openhands.sdk.context.agent_context import AgentContext

        settings = OpenHandsAgentSettings(
            llm=LLM(model="openai/local-model"),
            tools=[{"name": "task_tool_set"}],
            agent_context=AgentContext(),
        )
        request = SimpleNamespace(tags={}, worktree=None, conversation_runtime="local")
        with patch.dict(os.environ, {
            "OPENHANDS_ASYNC_SUBAGENTS": "true",
            "OPENHANDS_SUBAGENT_MAX_ACTIVE": "6",
            "MODEL_QUEUE_CONCURRENCY": "1",
        }):
            launch = local_execution.apply_subagent_batching(
                ResolvedLaunch(settings=settings), request,
            )

        self.assertEqual(launch.settings.tool_concurrency_limit, 6)
        suffix = launch.settings.agent_context.system_message_suffix
        self.assertIn("six children can be active", suffix)
        self.assertIn("inference slots", suffix)
        self.assertIn("task_poll with all task IDs", suffix)
        self.assertIn("task_stop", suffix)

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

    def test_child_condenser_default_is_bounded_to_child_context(self):
        from openhands.agent_server.async_subagents import bounded_condenser_max_tokens

        self.assertEqual(bounded_condenser_max_tokens(None, 95904), 76723)
        self.assertEqual(bounded_condenser_max_tokens(20000, 95904), 20000)
        self.assertEqual(bounded_condenser_max_tokens(100000, 95904), 76723)

    def test_async_task_tool_runs_six_background_children_and_polls_results(self):
        from openhands.agent_server.async_subagents import (
            TaskPollObservation,
            register_async_task_toolset,
        )
        import openhands.agent_server.async_subagents as async_subagents

        child_count = 6
        gate = threading.Barrier(child_count)

        class ConcurrentChildLLM(TestLLM):
            _gate: ClassVar[threading.Barrier] = gate

            def completion(self, messages, tools=None, **kwargs):
                self._gate.wait(timeout=10)
                return super().completion(messages=messages, tools=tools, **kwargs)

        names = [f"async-smoke-{uuid.uuid4().hex[:10]}-{index}" for index in range(child_count)]
        # Six background workers must overlap even when model inference itself
        # is separately constrained to one serving slot.
        # These synthetic children are read-only so the concurrency barrier can
        # verify that the legacy worker pool actually overlaps their turns.
        for patcher in (
            patch.dict(os.environ, {"OPENHANDS_ASYNC_SUBAGENTS": "true"}),
            patch.object(async_subagents, "MAX_ACTIVE_SUBAGENTS", child_count),
            patch.object(
                async_subagents,
                "READ_ONLY_SUBAGENTS",
                async_subagents.READ_ONLY_SUBAGENTS.union(names),
            ),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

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
                content=[TextContent(text=f"Checking all six tasks, poll {index}.")],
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
                    tool_concurrency_limit=child_count,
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
                self.assertGreaterEqual(len(poll_results), 1)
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
