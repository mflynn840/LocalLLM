"""Background sub-agent tools with explicit task polling.

OpenHands SDK 1.63.1's built-in ``task`` executor blocks until a child finishes.
This adapter keeps the SDK's child-conversation construction and adds a
background worker pool plus a poll tool, so a parent can start independent
children before collecting their results.
"""

from __future__ import annotations

import logging
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import ClassVar

from pydantic import BaseModel, Field

from openhands.sdk import TextContent
from openhands.sdk.conversation.impl.local_conversation import LocalConversation
from openhands.sdk.subagent import SubAgentScope, get_factory_info
from openhands.sdk.tool import (
    Action,
    DeclaredResources,
    Observation,
    ToolAnnotations,
    ToolDefinition,
    ToolExecutor,
    register_tool,
)
from openhands.sdk.tool.registry import registered_tool_class
from openhands.tools.task import TaskToolSet
from openhands.tools.task.definition import TaskAction, TaskObservation, TaskTool
from openhands.tools.task.manager import Task, TaskManager, TaskStatus
from .prompt_budget import resolve_context_budget


logger = logging.getLogger(__name__)
MAX_ACTIVE_SUBAGENTS = 6
MAX_POLL_WAIT_SECONDS = 30
QWEN_CONTEXT_WINDOWS = (
    16384, 32768, 49152, 65536, 81920, 98304, 100000, 131072,
    163840, 196608, 200000, 229376, 245760, 250000,
)
QWEN_SUBAGENT_MODEL = re.compile(
    r"(?P<prefix>(?:litellm_proxy/)?openhands-qwen4-35b-a3b-heretic-q[^/]+-ctx)"
    r"(?P<context>\d+)"
)


def qwen_subagent_context(parent_llm):
    """Report the effective child window and any parent/model ceiling."""
    match = QWEN_SUBAGENT_MODEL.fullmatch(str(parent_llm.model))
    if match is None:
        return None

    parent_context = int(match.group("context"))
    desired_context = int(os.environ.get("OPENHANDS_SUBAGENT_CONTEXT", "100000"))
    server_context = int(os.environ.get("CONTEXT_SIZE", "1000000"))
    model_limit = int(os.environ.get("OPENHANDS_MODEL_CONTEXT_MAX", str(server_context)))
    qwen_limit = int(os.environ.get("OPENHANDS_QWEN4_CONTEXT_MAX", "250000"))
    if min(desired_context, server_context, model_limit, qwen_limit) < 1:
        raise ValueError(
            "Qwen child context settings must be positive token counts; check "
            "OPENHANDS_SUBAGENT_CONTEXT, CONTEXT_SIZE, OPENHANDS_MODEL_CONTEXT_MAX, "
            "and OPENHANDS_QWEN4_CONTEXT_MAX."
        )
    ceiling = min(parent_context, server_context, model_limit, qwen_limit)
    child_context = max(
        (size for size in QWEN_CONTEXT_WINDOWS if size <= min(desired_context, ceiling)),
        default=None,
    )
    return child_context, desired_context, ceiling


def qwen_subagent_llm(parent_llm):
    """Return a per-child Qwen route sized for delegated work, if applicable."""
    selection = qwen_subagent_context(parent_llm)
    if selection is None:
        return parent_llm
    child_context, _desired_context, _ceiling = selection
    if child_context is None:
        raise ValueError(
            f"No supported Qwen child context window fits the configured limit of "
            f"{_ceiling:,} tokens; the minimum supported child window is "
            f"{min(QWEN_CONTEXT_WINDOWS):,} tokens."
        )
    match = QWEN_SUBAGENT_MODEL.fullmatch(str(parent_llm.model))
    if match is None or child_context == int(match.group("context")):
        return parent_llm

    reserve = int(os.environ.get("OPENHANDS_OUTPUT_RESERVE_TOKENS", "4096"))
    budget = resolve_context_budget(child_context, reserve)
    return parent_llm.model_copy(update={
        "model": f"{match.group('prefix')}{child_context}",
        "max_input_tokens": budget["input_tokens"],
        "max_output_tokens": budget["output_reserve_tokens"],
    })


class ContextAwareTaskManager(TaskManager):
    """Use smaller context routes for child Qwen conversations."""

    def _get_sub_agent_from_factory(self, factory):
        sub_agent = super()._get_sub_agent_from_factory(factory)
        parent_llm = sub_agent.llm
        child_llm = qwen_subagent_llm(parent_llm)
        if child_llm is parent_llm:
            return sub_agent

        updates = {"llm": child_llm}
        condenser = getattr(sub_agent, "condenser", None)
        condenser_llm = getattr(condenser, "llm", None)
        if condenser is not None and condenser_llm is not None and condenser_llm.model == parent_llm.model:
            condenser_updates = {
                "llm": child_llm.model_copy(update={"usage_id": "condenser", "stream": False}),
            }
            if hasattr(condenser, "max_tokens"):
                condenser_updates["max_tokens"] = min(
                    int(condenser.max_tokens),
                    child_llm.max_input_tokens * 80 // 100,
                )
            updates["condenser"] = condenser.model_copy(update=condenser_updates)
        return sub_agent.model_copy(update=updates)


class TaskPollAction(Action):
    """Wait for a child task to change state and return its latest result."""

    task_ids: list[str] = Field(
        min_length=1,
        max_length=MAX_ACTIVE_SUBAGENTS,
        description="IDs returned by task when background sub-agents were started.",
    )
    wait_seconds: int = Field(
        default=0,
        ge=0,
        le=MAX_POLL_WAIT_SECONDS,
        description=(
            "Wait up to this many seconds for at least one task to finish or change "
            "state, then return the latest status for every requested task."
        ),
    )


class TaskStopAction(Action):
    """Request interruption of one active background child."""

    task_id: str = Field(description="ID returned by task when the child was started.")


class TaskPollEntry(BaseModel):
    task_id: str
    subagent: str
    status: str
    result: str | None = None
    error: str | None = None


class TaskPollObservation(Observation):
    """Structured status and output for a batch of child tasks."""

    tasks: list[TaskPollEntry] = Field(default_factory=list)


class AsyncTaskExecutor(ToolExecutor):
    """Start child conversations in the background and expose bounded polling."""

    def __init__(self, manager: TaskManager | None = None) -> None:
        self._manager = manager or TaskManager()
        self._pool = ThreadPoolExecutor(
            max_workers=MAX_ACTIVE_SUBAGENTS,
            thread_name_prefix="openhands-subagent",
        )
        self._condition = threading.Condition(threading.RLock())
        self._parent_attached = False
        self._closed = False
        self._manager_closed = False
        self._subagent_names: dict[str, str] = {}

    def __call__(
        self,
        action: TaskAction | TaskPollAction | TaskStopAction,
        conversation: LocalConversation | None = None,
    ) -> TaskObservation | TaskPollObservation:
        if isinstance(action, TaskPollAction):
            return self.poll(action)
        if isinstance(action, TaskStopAction):
            return self.stop(action)
        return self.start(action, conversation)

    def start(
        self,
        action: TaskAction,
        conversation: LocalConversation | None,
    ) -> TaskObservation:
        if conversation is None:
            return TaskObservation.from_text(
                text="A parent conversation is required to start a sub-agent.",
                task_id="unknown",
                subagent=action.subagent_type,
                status="error",
                is_error=True,
            )

        parent_llm = getattr(getattr(conversation, "agent", None), "llm", None)
        try:
            selection = qwen_subagent_context(parent_llm) if parent_llm is not None else None
            if selection is not None and selection[0] is None:
                raise ValueError(
                    f"No supported Qwen child context window fits the configured limit of "
                    f"{selection[2]:,} tokens; the minimum supported child window is "
                    f"{min(QWEN_CONTEXT_WINDOWS):,} tokens. No child was started."
                )
            inference_slots = max(
                1,
                int(os.environ.get(
                    "MODEL_QUEUE_CONCURRENCY",
                    os.environ.get("STRATA_PARALLEL", "1"),
                )),
            )
        except (TypeError, ValueError) as exc:
            return TaskObservation.from_text(
                text=f"Could not start sub-agent: {exc}",
                task_id="unknown",
                subagent=action.subagent_type,
                status="error",
                is_error=True,
            )

        with self._condition:
            if self._closed:
                return TaskObservation.from_text(
                    text="The parent conversation is closing; no new sub-agent can start.",
                    task_id="unknown",
                    subagent=action.subagent_type,
                    status="error",
                    is_error=True,
                )

            try:
                if not self._parent_attached:
                    self._manager.attach_parent(conversation)
                    self._parent_attached = True

                active = self._active_tasks()
                if len(active) >= MAX_ACTIVE_SUBAGENTS:
                    return TaskObservation.from_text(
                        text=(
                            f"Already running {MAX_ACTIVE_SUBAGENTS} sub-agents. "
                            "Poll or wait for a task to finish before starting another."
                        ),
                        task_id="unknown",
                        subagent=action.subagent_type,
                        status="error",
                        is_error=True,
                    )

                if action.resume:
                    previous = self._get_task(action.resume)
                    if previous is None:
                        raise ValueError(f"Task {action.resume!r} was not found.")
                    if previous.status == TaskStatus.RUNNING:
                        raise ValueError(f"Task {action.resume!r} is already running.")
                    task = self._manager._resume_task(
                        resume=action.resume,
                        subagent_type=action.subagent_type,
                    )
                else:
                    task = self._manager._create_task(
                        subagent_type=action.subagent_type,
                        description=action.description,
                    )
                self._subagent_names[task.id] = action.subagent_type
                self._pool.submit(self._run_task, task, action.prompt)
            except Exception as exc:
                logger.warning("Could not start sub-agent task: %s", exc, exc_info=True)
                return TaskObservation.from_text(
                    text=f"Could not start sub-agent: {exc}",
                    task_id=action.resume or "unknown",
                    subagent=action.subagent_type,
                    status="error",
                    is_error=True,
                )

        context_note = f" The model gateway has {inference_slots} inference slot(s); other child requests wait in its queue."
        if selection is not None:
            child_context, requested_context, ceiling = selection
            if child_context < requested_context:
                context_note = (
                    f" The requested {requested_context:,}-token child window exceeds the "
                    f"parent/model limit of {ceiling:,}; using {child_context:,} tokens."
                    f" The model gateway has {inference_slots} inference slot(s); other child "
                    "requests wait in its queue."
                )
            else:
                context_note = (
                    f" Child context: up to {child_context:,} tokens. The model gateway has "
                    f"{inference_slots} inference slot(s); other child requests wait in its queue."
                )
        return TaskObservation.from_text(
            text=(
                "Started in the background. Start any other independent tasks, then "
                "use task_poll with this task ID to collect its status and result."
                f"{context_note}"
            ),
            task_id=task.id,
            subagent=action.subagent_type,
            status="running",
        )

    def poll(self, action: TaskPollAction) -> TaskPollObservation:
        with self._condition:
            before = {
                task_id: self._task_status(task_id)
                for task_id in action.task_ids
            }
            if action.wait_seconds:
                self._condition.wait_for(
                    lambda: (
                        all(
                            self._task_status(task_id) != TaskStatus.RUNNING.value
                            for task_id in action.task_ids
                        )
                        or any(
                            self._task_status(task_id) != old_status
                            for task_id, old_status in before.items()
                        )
                    ),
                    timeout=action.wait_seconds,
                )
            entries = [self._task_entry(task_id) for task_id in action.task_ids]

        lines = []
        for entry in entries:
            lines.append(
                f"Task ID: {entry.task_id}\n"
                f"Sub-agent: {entry.subagent}\nStatus: {entry.status}"
            )
            if entry.result:
                lines.append(f"Result:\n{entry.result}")
            if entry.error:
                lines.append(f"Error:\n{entry.error}")
        return TaskPollObservation.from_text(
            text="\n\n".join(lines),
            tasks=entries,
            is_error=any(entry.status == "unknown" for entry in entries),
        )

    def stop(self, action: TaskStopAction) -> TaskObservation:
        with self._condition:
            task = self._get_task(action.task_id)
            if task is None:
                return TaskObservation.from_text(
                    text=f"No task with ID {action.task_id!r} exists in this conversation.",
                    task_id=action.task_id,
                    subagent="unknown",
                    status="error",
                    is_error=True,
                )
            subagent = self._subagent_names.get(action.task_id, "sub-agent")
            if task.status != TaskStatus.RUNNING:
                return TaskObservation.from_text(
                    text=task.result or task.error or "The task has already stopped.",
                    task_id=task.id,
                    subagent=subagent,
                    status=task.status.value,
                    is_error=task.status == TaskStatus.ERROR,
                )
            child = task.conversation

        if child is not None:
            try:
                child.interrupt()
            except Exception as exc:
                logger.warning("Could not interrupt sub-agent %s: %s", task.id, exc)
                return TaskObservation.from_text(
                    text=f"Could not interrupt the child: {exc}",
                    task_id=task.id,
                    subagent=subagent,
                    status="error",
                    is_error=True,
                )
        return TaskObservation.from_text(
            text="Stop requested. Poll this task again to confirm its final status.",
            task_id=task.id,
            subagent=subagent,
            status="running",
        )

    def _active_tasks(self) -> list[Task]:
        with self._manager._tasks_lock:
            return [
                task for task in self._manager._tasks.values()
                if task.status == TaskStatus.RUNNING
            ]

    def _get_task(self, task_id: str) -> Task | None:
        with self._manager._tasks_lock:
            return self._manager._tasks.get(task_id)

    def _task_status(self, task_id: str) -> str:
        task = self._get_task(task_id)
        return task.status.value if task is not None else "unknown"

    def _task_entry(self, task_id: str) -> TaskPollEntry:
        task = self._get_task(task_id)
        if task is None:
            return TaskPollEntry(
                task_id=task_id,
                subagent="unknown",
                status="unknown",
                error="No task with this ID exists in the current conversation.",
            )

        return TaskPollEntry(
            task_id=task.id,
            subagent=self._subagent_names.get(task_id, "sub-agent"),
            status=task.status.value,
            result=task.result,
            error=task.error,
        )

    def _run_task(self, task: Task, prompt: str) -> None:
        try:
            self._manager._run_task(task=task, prompt=prompt)
        except Exception as exc:  # TaskManager handles ordinary task failures itself.
            logger.error("Background sub-agent %s failed: %s", task.id, exc, exc_info=True)
            task.set_error(str(exc))
        finally:
            with self._condition:
                self._condition.notify_all()
                should_close_manager = self._closed and not self._active_tasks()
            if should_close_manager:
                self._close_manager_once()

    def interrupt(self) -> None:
        """Signal running children when their parent conversation is interrupted."""
        for task in self._active_tasks():
            child = task.conversation
            if child is not None:
                try:
                    child.interrupt()
                except Exception:
                    logger.debug("Could not interrupt sub-agent %s", task.id, exc_info=True)

    def close(self) -> None:
        with self._condition:
            if self._closed:
                return
            self._closed = True
        self.interrupt()
        self._pool.shutdown(wait=False, cancel_futures=True)
        if not self._active_tasks():
            self._close_manager_once()

    def _close_manager_once(self) -> None:
        with self._condition:
            if self._manager_closed:
                return
            self._manager_closed = True
        self._manager.close()


class AsyncTaskTool(TaskTool):
    """``task`` now starts work and returns immediately with a pollable ID."""

    name = TaskTool.name

    @classmethod
    def create(cls, executor: AsyncTaskExecutor, description: str) -> list[TaskTool]:
        return [
            cls(
                action_type=TaskAction,
                observation_type=TaskObservation,
                description=description,
                annotations=ToolAnnotations(
                    title="task",
                    readOnlyHint=False,
                    destructiveHint=True,
                    idempotentHint=False,
                    openWorldHint=True,
                ),
                executor=executor,
            )
        ]


class TaskPollTool(ToolDefinition[TaskPollAction, TaskPollObservation]):
    name = "task_poll"
    user_selectable: ClassVar[bool] = False

    @classmethod
    def create(cls, executor: AsyncTaskExecutor, description: str) -> list[TaskPollTool]:
        return [
            cls(
                action_type=TaskPollAction,
                observation_type=TaskPollObservation,
                description=description,
                annotations=ToolAnnotations(
                    title="task_poll",
                    readOnlyHint=True,
                    destructiveHint=False,
                    idempotentHint=True,
                    openWorldHint=False,
                ),
                executor=executor,
            )
        ]


class TaskStopTool(ToolDefinition[TaskStopAction, TaskObservation]):
    name = "task_stop"
    user_selectable: ClassVar[bool] = False

    @classmethod
    def create(cls, executor: AsyncTaskExecutor, description: str) -> list[TaskStopTool]:
        return [
            cls(
                action_type=TaskStopAction,
                observation_type=TaskObservation,
                description=description,
                annotations=ToolAnnotations(
                    title="task_stop",
                    readOnlyHint=False,
                    destructiveHint=True,
                    idempotentHint=True,
                    openWorldHint=False,
                ),
                executor=executor,
            )
        ]


class AsyncTaskToolSet(TaskToolSet):
    """Resolve the normal task-tool setting to background start/poll tools."""

    name = TaskToolSet.name

    @classmethod
    def create(
        cls,
        conv_state,
        confirmation_handler=None,
        sub_agent_scope: SubAgentScope | dict[str, bool] | None = None,
    ) -> list[ToolDefinition]:
        scope = SubAgentScope.model_validate(sub_agent_scope or {})
        if scope.restricts:
            from openhands.sdk.subagent import get_registered_agent_definitions
            from openhands.tools.task.definition import _offered

            registered = {
                definition.name
                for definition in get_registered_agent_definitions()
                if _offered(scope, conv_state.agent, definition)
            }
            agent_types = get_factory_info(lambda definition: definition.name in registered)
        else:
            agent_types = get_factory_info()

        executor = AsyncTaskExecutor(ContextAwareTaskManager(
            confirmation_handler=confirmation_handler,
            sub_agent_scope=scope,
        ))
        start_description = (
            "Start a sub-agent in the background and return its task ID immediately. "
            "Start independent tasks before polling. There can be at most six active "
            "children per conversation. Use task_stop if a child is no longer needed, "
            "then poll to confirm it stopped. For the local Qwen model, child conversations "
            "use up to the configured child context (100k by default); the shared inference "
            "queue runs one model request at a time, so these jobs are asynchronous but do "
            "not create six simultaneous GPU generations. Queue or context-limit failures "
            "are returned in the task status.\n\nAvailable sub-agents:\n"
            f"{agent_types}"
        )
        poll_description = (
            "Poll one or more background sub-agent task IDs. Optionally wait up to "
            "30 seconds for any requested task to change state. Returns each task's "
            "status and completed result; repeat until each task is completed or errored."
        )
        stop_description = (
            "Request interruption of an active background sub-agent by task ID. "
            "Poll it afterward to confirm the final status."
        )
        return [
            *AsyncTaskTool.create(executor, start_description),
            *TaskPollTool.create(executor, poll_description),
            *TaskStopTool.create(executor, stop_description),
        ]


_REGISTER_LOCK = threading.Lock()


def register_async_task_toolset() -> None:
    """Make ``task_tool_set`` resolve to the background-capable implementation."""
    with _REGISTER_LOCK:
        if registered_tool_class(TaskToolSet.name) is AsyncTaskToolSet:
            return
        register_tool(TaskToolSet.name, AsyncTaskToolSet)
