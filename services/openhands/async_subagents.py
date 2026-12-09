"""Bounded background sub-agent fan-out for OpenHands.

Children run as pollable background tasks. Their model generations still pass
through the separately bounded inference queue, so task concurrency does not
implicitly increase KV-cache or GPU concurrency.
"""

from __future__ import annotations

import logging
import json
import os
import re
import threading
import shlex
import time
from contextlib import nullcontext
from concurrent.futures import Future, ThreadPoolExecutor
from typing import ClassVar

from pydantic import BaseModel, Field

from openhands.sdk import TextContent
from openhands.sdk.conversation.impl.local_conversation import LocalConversation
from openhands.sdk.conversation.response_utils import get_agent_final_response
from openhands.sdk.subagent import SubAgentScope, get_agent_factory, get_factory_info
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
from openhands.tools.task.impl import TaskExecutor
from openhands.tools.task.manager import Task, TaskManager, TaskStatus
from openhands.tools.terminal.definition import (
    TerminalAction,
    TerminalObservation,
    TerminalTool,
)
from openhands.tools.terminal.impl import TerminalExecutor
from .prompt_budget import resolve_context_budget


logger = logging.getLogger(__name__)


def _positive_int_env(name: str, fallback: int) -> int:
    try:
        value = int(os.environ.get(name, str(fallback)))
    except (TypeError, ValueError):
        return fallback
    return value if value > 0 else fallback


def _inference_slot_count() -> int:
    return max(
        1,
        _positive_int_env(
            "MODEL_QUEUE_CONCURRENCY",
            _positive_int_env("STRATA_PARALLEL", 1),
        ),
    )


def _task_description_key(description: str) -> str:
    """Normalize retry labels so a failed tool call cannot silently duplicate work."""
    value = re.sub(r"\s+(?:retry|again|attempt)(?:\s*#?\s*\d+)?\s*$", "", description, flags=re.I)
    return re.sub(r"\s+", " ", value.casefold()).strip()


MAX_SUPPORTED_SUBAGENTS = 6
MAX_ACTIVE_SUBAGENTS = min(
    MAX_SUPPORTED_SUBAGENTS,
    _positive_int_env("OPENHANDS_SUBAGENT_MAX_ACTIVE", MAX_SUPPORTED_SUBAGENTS),
)
MAX_POLL_WAIT_SECONDS = 30
DEFAULT_SUBAGENT_TIMEOUT_SECONDS = 1200
MAX_SUBAGENT_TIMEOUT_SECONDS = 3600
READ_ONLY_SUBAGENTS = frozenset({"repo-scout", "diff-reviewer"})
SUBAGENT_MODEL_HEADER = "X-OpenHands-Subagent-Model"
NON_RETRYABLE_DELEGATION_ERROR = re.compile(
    r"\b4\d\d\b|no supported .*context window|unsupported model|invalid model|"
    r"not configured|configuration error|invalid configuration|missing required|"
    r"not found|unknown sub-agent|not registered|invalid setting|must be positive|"
    r"invalid literal for int|context settings|token count",
    re.IGNORECASE,
)
SHELL_META = re.compile(r"[;&|<>`$\\\n\r]")
READ_ONLY_COMMANDS = frozenset({
    "cat", "diff", "file", "git", "grep", "head", "ls", "pwd",
    "rg", "sed", "stat", "tail", "wc",
})
READ_ONLY_GIT_COMMANDS = frozenset({
    "diff", "grep", "log", "ls-files", "rev-parse", "show", "status",
})
FORBIDDEN_READ_ONLY_ARGS = frozenset({
    "--delete", "--exec", "--execdir", "--ext-diff", "--output",
    "--output-indicator-new", "--pre", "--pre-glob", "--textconv",
    "-delete", "-exec", "-execdir",
    "-i", "-ok", "-okdir",
})


def _non_retryable_delegation_reason(error: object) -> str | None:
    response = getattr(error, "response", None)
    status = getattr(error, "status_code", None) or getattr(response, "status_code", None)
    try:
        if status is not None and 400 <= int(status) < 500:
            return str(error)
    except (TypeError, ValueError):
        pass
    message = str(error).strip()
    if NON_RETRYABLE_DELEGATION_ERROR.search(message):
        return message
    return None


def _policy_observation(
    observation: TaskObservation,
    *,
    delegation_disabled: bool = False,
    reason: str | None = None,
) -> DelegationTaskObservation:
    data = {
        **observation.model_dump(),
        "delegation_disabled": delegation_disabled,
        "reason": reason,
    }
    if delegation_disabled and reason:
        data["content"] = [TextContent(text=(
            f"{json.dumps({'delegation_disabled': True, 'reason': reason})}\n"
            f"{observation.text}"
        ))]
    return DelegationTaskObservation.model_validate(data)
QWEN_CONTEXT_WINDOWS = (
    16384, 32768, 49152, 65536, 81920, 98304, 100000, 131072,
    163840, 196608, 200000, 229376, 245760, 250000,
)
QWEN_SUBAGENT_MODEL = re.compile(
    r"(?P<prefix>(?:litellm_proxy/)?openhands-qwen4-35b-a3b-heretic-q[^/]+-ctx)"
    r"(?P<context>\d+)"
)


def qwen_subagent_context(parent_llm, requested_context: int | None = None):
    """Report the effective child window and any parent/model ceiling."""
    match = QWEN_SUBAGENT_MODEL.fullmatch(str(parent_llm.model))
    if match is None:
        return None

    parent_context = int(match.group("context"))
    desired_context = requested_context or _positive_int_env(
        "OPENHANDS_SUBAGENT_CONTEXT", 49152
    )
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


def bounded_condenser_max_tokens(configured_max_tokens, child_max_input_tokens: int) -> int:
    """Bound a child condenser to its child context, including unset defaults."""
    child_limit = int(child_max_input_tokens) * 80 // 100
    if configured_max_tokens is None:
        return child_limit
    return min(int(configured_max_tokens), child_limit)


def _selected_subagent_model(parent_llm) -> tuple[str, str] | None:
    headers = getattr(parent_llm, "extra_headers", None) or {}
    selection = next(
        (value for key, value in headers.items() if key.lower() == SUBAGENT_MODEL_HEADER.lower()),
        None,
    )
    if not selection:
        return None
    try:
        alias, quant = str(selection).split("|", 1)
    except ValueError as exc:
        raise ValueError("The selected child model route is malformed.") from exc
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", alias) or not re.fullmatch(
        r"[a-zA-Z0-9][a-zA-Z0-9._-]*", quant
    ):
        raise ValueError("The selected child model route is invalid.")
    return alias, quant


def _selected_subagent_context(alias: str, requested_context: int | None = None):
    desired_context = requested_context or _positive_int_env(
        "OPENHANDS_SUBAGENT_CONTEXT", 49152
    )
    server_context = int(os.environ.get("CONTEXT_SIZE", "1000000"))
    model_limit = int(os.environ.get("OPENHANDS_MODEL_CONTEXT_MAX", str(server_context)))
    ceiling = min(server_context, model_limit)
    if alias == "qwen4-35b-a3b-heretic":
        qwen_limit = int(os.environ.get("OPENHANDS_QWEN4_CONTEXT_MAX", "250000"))
        ceiling = min(ceiling, qwen_limit)
    if min(desired_context, server_context, model_limit, ceiling) < 1:
        raise ValueError("Selected child model context limits must be positive token counts.")
    child_context = max(
        (size for size in QWEN_CONTEXT_WINDOWS if size <= min(desired_context, ceiling)),
        default=None,
    )
    return child_context, desired_context, ceiling


def qwen_subagent_llm(parent_llm, requested_context: int | None = None):
    """Return a specialist-sized child route, honoring an optional UI selection."""
    selected_model = _selected_subagent_model(parent_llm)
    if selected_model is not None:
        alias, quant = selected_model
        child_context, _desired_context, ceiling = _selected_subagent_context(
            alias, requested_context
        )
        if child_context is None:
            raise ValueError(
                f"No supported child context window fits the configured limit of "
                f"{ceiling:,} tokens; the minimum supported child window is "
                f"{min(QWEN_CONTEXT_WINDOWS):,} tokens."
            )
        reserve = _positive_int_env("OPENHANDS_OUTPUT_RESERVE_TOKENS", 4096)
        budget = resolve_context_budget(child_context, reserve)
        child_llm = parent_llm.model_copy(update={
            "model": f"litellm_proxy/openhands-{alias}-q{quant}-ctx{child_context}",
            "max_input_tokens": budget["input_tokens"],
            "max_output_tokens": budget["output_reserve_tokens"],
        })
        if alias == "qwen4-35b-a3b-heretic":
            child_llm = child_llm.model_copy(update={
                "capability_overrides": {
                    **(child_llm.capability_overrides or {}),
                    "supports_vision": True,
                },
            })
    else:
        selection = qwen_subagent_context(parent_llm, requested_context)
        if selection is None:
            child_llm = parent_llm
        else:
            child_context, _desired_context, ceiling = selection
            if child_context is None:
                raise ValueError(
                    f"No supported Qwen child context window fits the configured limit of "
                    f"{ceiling:,} tokens; the minimum supported child window is "
                    f"{min(QWEN_CONTEXT_WINDOWS):,} tokens."
                )
            match = QWEN_SUBAGENT_MODEL.fullmatch(str(parent_llm.model))
            if match is None or child_context == int(match.group("context")):
                child_llm = parent_llm
            else:
                reserve = _positive_int_env("OPENHANDS_OUTPUT_RESERVE_TOKENS", 4096)
                budget = resolve_context_budget(child_context, reserve)
                child_llm = parent_llm.model_copy(update={
                    "model": f"{match.group('prefix')}{child_context}",
                    "max_input_tokens": budget["input_tokens"],
                    "max_output_tokens": budget["output_reserve_tokens"],
                })

    # The queue treats these requests as background work so interactive parent
    # turns can move ahead of children waiting for a serving slot.
    extra_headers = dict(getattr(child_llm, "extra_headers", None) or {})
    for key in list(extra_headers):
        if key.lower() == SUBAGENT_MODEL_HEADER.lower():
            extra_headers.pop(key)
    extra_headers["X-OpenHands-Priority"] = "background"
    return child_llm.model_copy(update={"extra_headers": extra_headers})


class DelegationTaskObservation(TaskObservation):
    delegation_disabled: bool = False
    reason: str | None = None


class ReadOnlyTerminalExecutor(ToolExecutor):
    """Reject shell features and commands that can mutate the shared workspace."""

    def __init__(self, terminal: TerminalExecutor) -> None:
        self._terminal = terminal

    @staticmethod
    def _allowed(action: TerminalAction) -> bool:
        if action.is_input or action.reset or SHELL_META.search(action.command):
            return False
        try:
            args = shlex.split(action.command)
        except ValueError:
            return False
        if not args:
            return False

        command = os.path.basename(args[0])
        if command not in READ_ONLY_COMMANDS:
            return False
        if any(
            arg in FORBIDDEN_READ_ONLY_ARGS
            or arg.startswith(("--output=", "--pre=", "--exec="))
            for arg in args[1:]
        ):
            return False
        if command == "git" and (
            len(args) < 2 or args[1] not in READ_ONLY_GIT_COMMANDS
        ):
            return False
        if command == "sed":
            scripts = [arg for arg in args[1:] if not arg.startswith("-")]
            if not scripts or not re.fullmatch(r"\d+(?:,\d+)?p", scripts[0]):
                return False
        return True

    def __call__(
        self,
        action: TerminalAction,
        conversation: LocalConversation | None = None,
    ) -> TerminalObservation:
        if not self._allowed(action):
            return TerminalObservation.from_text(
                text=(
                    "This specialist has a read-only terminal. Use a single read-only "
                    "command such as rg, sed, git diff, or git status; shell chaining, "
                    "redirection, interactive input, and mutating commands are disabled."
                ),
                is_error=True,
                command=action.command,
                exit_code=126,
            )
        return self._terminal(action, conversation)

    def close(self) -> None:
        self._terminal.close()


class ReadOnlyTerminalTool(TerminalTool):
    """Terminal tool whose executor accepts only bounded read-only commands."""

    name = "read_only_terminal"
    user_selectable: ClassVar[bool] = False
    catalog_description: ClassVar[str] = "Run a read-only shell command."

    @classmethod
    def create(cls, conv_state, **params) -> list[ReadOnlyTerminalTool]:
        working_dir = conv_state.workspace.working_dir
        if not os.path.isdir(working_dir):
            raise ValueError(f"working_dir {working_dir!r} is not a valid directory")
        terminal_options = {
            key: params[key]
            for key in (
                "username", "no_change_timeout_seconds", "terminal_type",
                "shell_path", "env", "full_output_save_dir", "max_panes",
                "max_observation_wait_seconds",
            )
            if key in params
        }
        terminal_options.setdefault("env", {})
        terminal_options["env"] = {
            **terminal_options["env"],
            "NO_COLOR": "1",
            "FORCE_COLOR": "0",
            "TERM": "dumb",
            "COLUMNS": "120",
            "LINES": "40",
            "CLICOLOR": "0",
            "CLICOLOR_FORCE": "0",
            "LS_COLORS": "",
            "GIT_OPTIONAL_LOCKS": "0",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "diff.external",
            "GIT_CONFIG_VALUE_0": "",
            "GIT_PAGER": "cat",
            "PAGER": "cat",
        }
        terminal = TerminalExecutor(working_dir=working_dir, **terminal_options)
        return [
            cls(
                action_type=TerminalAction,
                observation_type=TerminalObservation,
                description=(
                    "Read-only terminal. Run one inspection command at a time: rg, "
                    "sed, cat, git diff, git status, git log, or similar. Shell "
                    "chaining, redirects, interactive input, and mutations are rejected."
                ),
                annotations=ToolAnnotations(
                    title="read-only terminal",
                    readOnlyHint=True,
                    destructiveHint=False,
                    idempotentHint=True,
                    openWorldHint=False,
                ),
                executor=ReadOnlyTerminalExecutor(terminal),
            )
        ]


register_tool(ReadOnlyTerminalTool.name, ReadOnlyTerminalTool)


class ContextAwareTaskManager(TaskManager):
    """Apply per-specialist model, time, and shared-workspace limits."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._parent_attach_lock = threading.RLock()
        self._task_state_lock = threading.RLock()
        self._task_subagents: dict[str, str] = {}
        self._timed_out_tasks: set[str] = set()
        self._workspace_write_lock = threading.Lock()

    def attach_parent(self, conversation: LocalConversation) -> None:
        with self._parent_attach_lock:
            super().attach_parent(conversation)

    def _create_task(self, subagent_type: str, description: str | None) -> Task:
        task = super()._create_task(subagent_type, description)
        with self._task_state_lock:
            self._task_subagents[task.id] = subagent_type
        return task

    def _resume_task(self, resume: str, subagent_type: str) -> Task:
        task = super()._resume_task(resume, subagent_type)
        with self._task_state_lock:
            self._task_subagents[task.id] = subagent_type
        return task

    def task_subagent(self, task_id: str) -> str:
        with self._task_state_lock:
            return self._task_subagents.get(task_id, "")

    def task_timed_out(self, task_id: str) -> bool:
        with self._task_state_lock:
            return task_id in self._timed_out_tasks

    @staticmethod
    def _specialist_timeout(subagent_type: str) -> int:
        try:
            metadata = get_agent_factory(subagent_type).definition.metadata
            requested = int(metadata.get("timeout_seconds", DEFAULT_SUBAGENT_TIMEOUT_SECONDS))
        except (AttributeError, TypeError, ValueError):
            requested = DEFAULT_SUBAGENT_TIMEOUT_SECONDS
        return max(1, min(requested, MAX_SUBAGENT_TIMEOUT_SECONDS))

    def _run_task(self, task: Task, prompt: str) -> Task:
        subagent_type = self.task_subagent(task.id)
        timeout_seconds = self._specialist_timeout(subagent_type)
        deadline = time.monotonic() + timeout_seconds
        # Only the two explicitly read-only profiles can overlap with a writer.
        # Unknown and write-capable specialists serialize for this workspace.
        workspace_guard = (
            nullcontext()
            if subagent_type in READ_ONLY_SUBAGENTS
            else self._workspace_write_lock
        )
        timed_out = threading.Event()

        def record_timeout() -> None:
            timed_out.set()
            with self._task_state_lock:
                self._timed_out_tasks.add(task.id)

        def interrupt_on_timeout() -> None:
            if task.status != TaskStatus.RUNNING:
                return
            record_timeout()
            # The manager may still be constructing the child conversation when
            # the deadline expires. Keep watching so it is interrupted as soon
            # as it becomes available instead of allowing an unbounded run.
            while task.status == TaskStatus.RUNNING and task.conversation is None:
                time.sleep(0.05)
            child = task.conversation
            if child is not None and task.status == TaskStatus.RUNNING:
                try:
                    child.interrupt()
                except Exception:
                    logger.debug("Could not interrupt timed-out sub-agent %s", task.id, exc_info=True)

        timer = threading.Timer(timeout_seconds, interrupt_on_timeout)
        timer.daemon = True
        timer.start()
        acquired_workspace_lock = False
        try:
            if workspace_guard is self._workspace_write_lock:
                acquired_workspace_lock = workspace_guard.acquire(
                    timeout=max(0.0, deadline - time.monotonic())
                )
                if not acquired_workspace_lock:
                    record_timeout()
                    task.set_error(
                        f"TIMED_OUT after {timeout_seconds} seconds waiting for the "
                        "shared-workspace write lock. No partial response was available."
                    )
                    return task
            if timed_out.is_set():
                task.set_error(
                    f"TIMED_OUT after {timeout_seconds} seconds before child execution "
                    "could begin. No partial response was available."
                )
                return task
            result = super()._run_task(task, prompt)
        finally:
            timer.cancel()
            if acquired_workspace_lock:
                workspace_guard.release()

        if timed_out.is_set():
            partial = None
            if result.conversation is not None:
                try:
                    partial = get_agent_final_response(
                        list(result.conversation.state.events)
                    ) or None
                except Exception:
                    logger.debug("Could not collect partial output for child %s", task.id, exc_info=True)
            partial = partial or result.result or result.error or "No partial response was available."
            result.set_error(
                f"TIMED_OUT after {timeout_seconds} seconds. Partial progress:\n{partial}"
            )
        return result

    def close(self) -> None:
        with self._tasks_lock:
            active = [
                task for task in self._tasks.values()
                if task.status == TaskStatus.RUNNING and task.conversation is not None
            ]
        for task in active:
            try:
                task.conversation.interrupt()
            except Exception:
                logger.debug("Could not interrupt child %s during manager close", task.id, exc_info=True)
        super().close()

    def _get_sub_agent_from_factory(self, factory):
        sub_agent = super()._get_sub_agent_from_factory(factory)
        parent_llm = sub_agent.llm
        requested_context = factory.definition.metadata.get("context_tokens")
        try:
            requested_context = int(requested_context) if requested_context is not None else None
        except (TypeError, ValueError):
            requested_context = None
        child_llm = qwen_subagent_llm(parent_llm, requested_context)

        updates = {"llm": child_llm}
        if factory.definition.name in READ_ONLY_SUBAGENTS:
            updates["tools"] = [
                tool.model_copy(update={"name": ReadOnlyTerminalTool.name})
                for tool in sub_agent.tools
                if tool.name in {TerminalTool.name, "TerminalTool"}
            ]
            # The repository MCP duplicates terminal search tools and caused
            # read-only scouts to fan out into repeated alternative searches.
            # Keep these specialists on one bounded terminal surface.
            updates["mcp_config"] = {}
        condenser = getattr(sub_agent, "condenser", None)
        condenser_llm = getattr(condenser, "llm", None)
        if condenser is not None and condenser_llm is not None and condenser_llm.model == parent_llm.model:
            condenser_updates = {
                "llm": child_llm.model_copy(update={"usage_id": "condenser", "stream": False}),
            }
            if hasattr(condenser, "max_tokens"):
                condenser_updates["max_tokens"] = bounded_condenser_max_tokens(
                    condenser.max_tokens,
                    child_llm.max_input_tokens,
                )
            updates["condenser"] = condenser.model_copy(update=condenser_updates)
        return sub_agent.model_copy(update=updates)


class TaskPollAction(Action):
    """Wait for a child task to change state and return its latest result."""

    task_ids: list[str] = Field(
        min_length=1,
        max_length=MAX_SUPPORTED_SUBAGENTS,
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
        self._manager = manager or ContextAwareTaskManager()
        self._pool = ThreadPoolExecutor(
            max_workers=MAX_ACTIVE_SUBAGENTS,
            thread_name_prefix="openhands-subagent",
        )
        self._condition = threading.Condition(threading.RLock())
        self._parent_attached = False
        self._closed = False
        self._manager_closed = False
        self._subagent_names: dict[str, str] = {}
        self._task_description_keys: dict[str, str] = {}
        self._task_stop_events: dict[str, threading.Event] = {}
        self._task_futures: dict[str, Future] = {}
        self._stopped_before_start: set[str] = set()
        self._delegation_disabled_reason: str | None = None

    def _disabled_observation(self, subagent_type: str) -> DelegationTaskObservation:
        reason = self._delegation_disabled_reason or "A non-retryable child error occurred."
        return DelegationTaskObservation.from_text(
            text=(
                f"{json.dumps({'delegation_disabled': True, 'reason': reason})} "
                "No further child tasks will be started in this conversation."
            ),
            task_id="unknown",
            subagent=subagent_type,
            status="error",
            is_error=True,
            delegation_disabled=True,
            reason=reason,
        )

    def _latch_non_retryable_error(self, error: object) -> str | None:
        reason = _non_retryable_delegation_reason(error)
        if reason is not None:
            with self._condition:
                if self._delegation_disabled_reason is None:
                    self._delegation_disabled_reason = reason
                self._condition.notify_all()
        return reason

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
    ) -> DelegationTaskObservation:
        if self._delegation_disabled_reason is not None:
            return self._disabled_observation(action.subagent_type)
        if conversation is None:
            return DelegationTaskObservation.from_text(
                text="A parent conversation is required to start a sub-agent.",
                task_id="unknown",
                subagent=action.subagent_type,
                status="error",
                is_error=True,
            )

        parent_llm = getattr(getattr(conversation, "agent", None), "llm", None)
        try:
            definition = get_agent_factory(action.subagent_type).definition
            requested_context = definition.metadata.get("context_tokens")
            requested_context = int(requested_context) if requested_context is not None else None
            selected_model = (
                _selected_subagent_model(parent_llm)
                if parent_llm is not None
                else None
            )
            if selected_model is not None:
                selection = _selected_subagent_context(selected_model[0], requested_context)
            elif parent_llm is not None:
                selection = qwen_subagent_context(parent_llm, requested_context)
            else:
                selection = None
            if selection is not None and selection[0] is None:
                raise ValueError(
                    f"No supported child context window fits the configured limit of "
                    f"{selection[2]:,} tokens; the minimum supported child window is "
                    f"{min(QWEN_CONTEXT_WINDOWS):,} tokens. No child was started."
                )
            inference_slots = _inference_slot_count()
        except (TypeError, ValueError) as exc:
            reason = self._latch_non_retryable_error(exc)
            return DelegationTaskObservation.from_text(
                text=(
                    f"{json.dumps({'delegation_disabled': True, 'reason': reason})}\n"
                    if reason is not None
                    else ""
                ) + f"Could not start sub-agent: {exc}",
                task_id="unknown",
                subagent=action.subagent_type,
                status="error",
                is_error=True,
                delegation_disabled=reason is not None,
                reason=reason,
            )

        with self._condition:
            if self._delegation_disabled_reason is not None:
                return self._disabled_observation(action.subagent_type)
            if self._closed:
                return DelegationTaskObservation.from_text(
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
                    return DelegationTaskObservation.from_text(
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
                    description_key = _task_description_key(action.description)
                    if description_key:
                        duplicate = next(
                            (
                                task_id
                                for task_id, existing_key in self._task_description_keys.items()
                                if existing_key == description_key
                                and self._subagent_names.get(task_id) == action.subagent_type
                            ),
                            None,
                        )
                        if duplicate is not None:
                            existing = self._get_task(duplicate)
                            existing_status = existing.status.value if existing is not None else "unknown"
                            return DelegationTaskObservation.from_text(
                                text=(
                                    f"An equivalent {action.subagent_type} task was already started as "
                                    f"{duplicate} and is {existing_status}. Do not start it again; "
                                    "poll or use that task's existing result. If the task failed, "
                                    "report the failure instead of repeating the same work."
                                ),
                                task_id=duplicate,
                                subagent=action.subagent_type,
                                status=existing_status,
                                is_error=existing_status in {"error", "unknown"},
                            )
                    task = self._manager._create_task(
                        subagent_type=action.subagent_type,
                        description=action.description,
                    )
                    if description_key:
                        self._task_description_keys[task.id] = description_key
                self._subagent_names[task.id] = action.subagent_type
                stop_event = threading.Event()
                self._task_stop_events[task.id] = stop_event
                self._task_futures[task.id] = self._pool.submit(
                    self._run_task, task, action.prompt, stop_event,
                )
            except Exception as exc:
                logger.warning("Could not start sub-agent task: %s", exc, exc_info=True)
                reason = self._latch_non_retryable_error(exc)
                if reason is not None:
                    return DelegationTaskObservation.from_text(
                        text=(
                            f"{json.dumps({'delegation_disabled': True, 'reason': reason})}\n"
                            f"Could not start sub-agent: {exc}"
                        ),
                        task_id=action.resume or "unknown",
                        subagent=action.subagent_type,
                        status="error",
                        is_error=True,
                        delegation_disabled=True,
                        reason=reason,
                    )
                return DelegationTaskObservation.from_text(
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
        return DelegationTaskObservation.from_text(
            text=(
                "Started in the background. Start any other independent tasks, then "
                "wait for them to finish before calling task_poll once with all task IDs."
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
        finish_before_start = False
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
            if action.task_id in self._stopped_before_start:
                return TaskObservation.from_text(
                    text="Stopped before child execution started.",
                    task_id=task.id,
                    subagent=subagent,
                    status="stopped",
                )
            if task.status != TaskStatus.RUNNING:
                timed_out = (
                    isinstance(self._manager, ContextAwareTaskManager)
                    and self._manager.task_timed_out(action.task_id)
                )
                return TaskObservation.from_text(
                    text=task.result or task.error or "The task has already stopped.",
                    task_id=task.id,
                    subagent=subagent,
                    status="timed_out" if timed_out else task.status.value,
                    is_error=task.status == TaskStatus.ERROR,
                )
            stop_event = self._task_stop_events.get(task.id)
            if stop_event is not None:
                stop_event.set()
            future = self._task_futures.get(task.id)
            finish_before_start = future is not None and future.cancel()
            child = task.conversation
            self._condition.notify_all()

        if finish_before_start:
            self._finish_stopped_before_start(task)
            return TaskObservation.from_text(
                text="Stopped before child execution started.",
                task_id=task.id,
                subagent=subagent,
                status="stopped",
            )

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
            text=(
                "Stop requested before the child conversation was ready; it will not start. "
                "Poll this task again to confirm its final status."
                if child is None
                else "Stop requested. Poll this task again to confirm its final status."
            ),
            task_id=task.id,
            subagent=subagent,
            status="running",
        )

    def _finish_stopped_before_start(self, task: Task) -> None:
        """Mark a canceled queued child terminal and release its conversation."""
        with self._condition:
            if task.status == TaskStatus.RUNNING:
                task.set_error("Stopped before child execution started.")
            self._stopped_before_start.add(task.id)
            self._task_stop_events.pop(task.id, None)
            self._task_futures.pop(task.id, None)
            self._condition.notify_all()

        try:
            self._manager._evict_task(task)
        except Exception:
            logger.debug("Could not release stopped child %s", task.id, exc_info=True)

        with self._condition:
            should_close_manager = self._closed and not self._active_tasks()
        if should_close_manager:
            self._close_manager_once()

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
        if task_id in self._stopped_before_start:
            return "stopped"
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

        if task_id in self._stopped_before_start:
            return TaskPollEntry(
                task_id=task_id,
                subagent=self._subagent_names.get(task_id, "sub-agent"),
                status="stopped",
                result="Stopped before child execution started.",
            )

        timed_out = (
            isinstance(self._manager, ContextAwareTaskManager)
            and self._manager.task_timed_out(task_id)
        )
        partial = None
        if task.status == TaskStatus.RUNNING and task.conversation is not None:
            try:
                partial = get_agent_final_response(
                    list(task.conversation.state.events)
                ) or None
            except Exception:
                logger.debug("Could not read partial result for child %s", task_id, exc_info=True)
        result = task.result or partial
        if timed_out:
            result = task.error or result
        return TaskPollEntry(
            task_id=task.id,
            subagent=self._subagent_names.get(task_id, "sub-agent"),
            status="timed_out" if timed_out else task.status.value,
            result=result[:2000] if result else None,
            error=task.error,
        )

    def _run_task(
        self,
        task: Task,
        prompt: str,
        stop_event: threading.Event,
    ) -> None:
        with self._condition:
            while (
                task.conversation is None
                and task.status == TaskStatus.RUNNING
                and not stop_event.is_set()
                and not self._closed
            ):
                # TaskManager currently attaches the child before submission.
                # Keep this guard safe if a future manager constructs it later.
                self._condition.wait(timeout=0.05)
            child = task.conversation
            stopped_before_start = stop_event.is_set() or self._closed

        if stopped_before_start:
            if child is not None:
                try:
                    child.interrupt()
                except Exception:
                    logger.debug("Could not interrupt stopped child %s", task.id, exc_info=True)
            self._finish_stopped_before_start(task)
            return

        try:
            self._manager._run_task(task=task, prompt=prompt)
            if task.error:
                self._latch_non_retryable_error(task.error)
        except Exception as exc:  # TaskManager handles ordinary task failures itself.
            logger.error("Background sub-agent %s failed: %s", task.id, exc, exc_info=True)
            task.set_error(str(exc))
            self._latch_non_retryable_error(exc)
        finally:
            with self._condition:
                self._task_stop_events.pop(task.id, None)
                self._task_futures.pop(task.id, None)
                self._condition.notify_all()
                should_close_manager = self._closed and not self._active_tasks()
            if should_close_manager:
                self._close_manager_once()

    def interrupt(self) -> None:
        """Signal running children when their parent conversation is interrupted."""
        for task in self._active_tasks():
            self.stop(TaskStopAction(task_id=task.id))

    def close(self) -> None:
        with self._condition:
            if self._closed:
                return
            self._closed = True
            self._condition.notify_all()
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
    """Background-mode ``task`` starts work and returns a pollable ID."""

    name = TaskTool.name

    @classmethod
    def create(cls, executor: AsyncTaskExecutor, description: str) -> list[TaskTool]:
        return [
            cls(
                action_type=TaskAction,
                observation_type=DelegationTaskObservation,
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


class PolicyTaskExecutor(ToolExecutor):
    """Use the SDK's blocking TaskExecutor with timeouts and a session breaker."""

    def __init__(self, manager: ContextAwareTaskManager) -> None:
        self._manager = manager
        self._executor = TaskExecutor(manager)
        self._state_lock = threading.RLock()
        self._delegation_disabled_reason: str | None = None
        self._child_slots = threading.BoundedSemaphore(MAX_ACTIVE_SUBAGENTS)

    @staticmethod
    def _disabled_observation(
        action: TaskAction,
        reason: str,
    ) -> DelegationTaskObservation:
        return DelegationTaskObservation.from_text(
            text=(
                f"{json.dumps({'delegation_disabled': True, 'reason': reason})} "
                "No further child tasks will be started in this conversation."
            ),
            task_id="unknown",
            subagent=action.subagent_type,
            status="error",
            is_error=True,
            delegation_disabled=True,
            reason=reason,
        )

    def __call__(
        self,
        action: TaskAction,
        conversation: LocalConversation | None = None,
    ) -> DelegationTaskObservation:
        with self._state_lock:
            reason = self._delegation_disabled_reason
        if reason is not None:
            return self._disabled_observation(action, reason)

        with self._child_slots:
            # A prior task in this batch may have failed while this call waited
            # for a child slot. Recheck the breaker before creating its child.
            with self._state_lock:
                reason = self._delegation_disabled_reason
            if reason is not None:
                return self._disabled_observation(action, reason)
            caught_error = None
            try:
                if conversation is not None:
                    self._manager.attach_parent(conversation)
                observation = self._executor(action, conversation)
            except Exception as exc:
                caught_error = exc
                observation = DelegationTaskObservation.from_text(
                    text=f"Could not run sub-agent task: {exc}",
                    task_id="unknown",
                    subagent=action.subagent_type,
                    status="error",
                    is_error=True,
                )
        failure_text = "\n".join(
            str(value)
            for value in (observation.text, getattr(observation, "error", None))
            if value
        )
        if "TIMED_OUT after " in failure_text:
            observation = observation.model_copy(update={"status": "timed_out"})
        reason = (
            _non_retryable_delegation_reason(caught_error)
            if caught_error is not None
            else None
        )
        if reason is None and observation.is_error:
            reason = _non_retryable_delegation_reason(failure_text)
        if reason is not None:
            with self._state_lock:
                if self._delegation_disabled_reason is None:
                    self._delegation_disabled_reason = reason
                reason = self._delegation_disabled_reason
        return _policy_observation(
            observation,
            delegation_disabled=reason is not None,
            reason=reason,
        )

    def close(self) -> None:
        self._executor.close()


class ConcurrentTaskTool(TaskTool):
    """SDK TaskTool whose independent calls may run in parallel as one batch."""

    name = TaskTool.name
    user_selectable: ClassVar[bool] = False

    @classmethod
    def create(
        cls,
        executor: PolicyTaskExecutor,
        description: str,
    ) -> list[ConcurrentTaskTool]:
        return [
            cls(
                action_type=TaskAction,
                observation_type=DelegationTaskObservation,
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
    """Resolve fan-out to background tasks with bounded polling."""

    name = TaskToolSet.name

    @classmethod
    def create(
        cls,
        conv_state,
        confirmation_handler=None,
        sub_agent_scope: SubAgentScope | dict[str, bool] | None = None,
    ) -> list[ToolDefinition]:
        scope = SubAgentScope.model_validate(sub_agent_scope or {})
        manager = ContextAwareTaskManager(
            confirmation_handler=confirmation_handler,
            sub_agent_scope=scope,
        )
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

        tool_concurrency = min(
            MAX_ACTIVE_SUBAGENTS,
            max(1, int(getattr(conv_state.agent, "tool_concurrency_limit", 1) or 1)),
        )
        if os.environ.get("OPENHANDS_ASYNC_SUBAGENTS", "true").lower() not in {
            "1", "true", "yes", "on",
        }:
            executor = PolicyTaskExecutor(manager)
            batch_description = (
                "Run a sub-agent task and return its completed result. For independent "
                "work, issue multiple task calls in the same assistant turn; the SDK "
                f"runs up to {tool_concurrency} calls at once and returns the results "
                "together in the next turn. Do not poll. Each child uses the child model "
                "selected in OpenHands plus its specialist-specific iteration, context, "
                "timeout, and workspace policies. A non-retryable "
                "4xx or configuration failure disables further delegation in this "
                "conversation.\n\nAvailable sub-agents:\n"
                f"{agent_types}"
            )
            return ConcurrentTaskTool.create(executor, batch_description)

        executor = AsyncTaskExecutor(manager)
        start_description = (
            "Start a sub-agent in the background and return its task ID immediately. "
            "Start independent tasks before waiting. There can be at most "
            f"{MAX_ACTIVE_SUBAGENTS} active children per conversation. Use task_stop if a "
            "child is no longer needed, then wait once with task_poll and all task IDs. "
            "Do not start the same described task twice; after a task ID is returned, poll that ID. "
            "If a task call is malformed or a child fails, inspect the error and report it instead "
            "of retrying the same task. "
            "Children use the OpenHands-selected child model and specialist-specific "
            "context and time limits; polling returns "
            "partial progress and marks timed-out tasks. A non-retryable 4xx or configuration "
            "failure disables further delegation in this conversation.\n\nAvailable sub-agents:\n"
            f"{agent_types}"
        )
        poll_description = (
            "Poll one or more background sub-agent task IDs. Optionally wait up to "
            "30 seconds for a requested task to change state. Returns status and partial "
            "progress for every ID. A timed_out result is terminal; use its partial "
            "progress and move on, or call task_stop for a task still running."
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
    """Install the adaptive, bounded implementation of ``task_tool_set``."""
    with _REGISTER_LOCK:
        if registered_tool_class(TaskToolSet.name) is AsyncTaskToolSet:
            return
        register_tool(TaskToolSet.name, AsyncTaskToolSet)
