"""Safely switch the mounted workspace of an idle OpenHands conversation."""

from __future__ import annotations

import os
from pathlib import Path
from uuid import UUID

from openhands.agent_server.utils import utc_now
from openhands.sdk.conversation.state import ConversationExecutionStatus
from openhands.sdk.workspace import LocalWorkspace


class WorkspaceSwitchBusy(ValueError):
    """Raised when a conversation still has work in flight."""


def configured_workspaces() -> tuple[Path, ...]:
    """Return configured, mounted project roots available to the agent server."""
    values = (
        os.environ.get("OPENHANDS_HOST_WORKSPACE_PATH"),
        os.environ.get("OPENHANDS_WORKSPACE_PATH"),
        os.environ.get("OPENHANDS_UNITY_PROJECT_PATH"),
    )
    result: list[Path] = []
    for value in values:
        if not value or not os.path.isabs(value):
            continue
        try:
            path = Path(value).resolve(strict=True)
            if path.is_dir() and os.access(path, os.R_OK | os.X_OK) and path not in result:
                result.append(path)
        except OSError:
            continue
    return tuple(result)


def resolve_configured_workspace(
    working_dir: str,
    registered_workspaces: tuple[str, ...] | list[str] = (),
) -> Path:
    if not isinstance(working_dir, str) or not os.path.isabs(working_dir):
        raise ValueError("Workspace must be an absolute path.")
    try:
        path = Path(working_dir).resolve(strict=True)
    except OSError as exc:
        raise ValueError("Workspace must be an accessible mounted directory.") from exc
    roots = configured_workspaces()
    registered_paths: set[Path] = set()
    for value in registered_workspaces:
        if not isinstance(value, str) or not os.path.isabs(value):
            continue
        try:
            registered = Path(value).resolve(strict=True)
        except OSError:
            continue
        if registered.is_dir() and any(root == registered or root in registered.parents for root in roots):
            registered_paths.add(registered)
    if path not in roots and path not in registered_paths:
        raise ValueError("Choose a configured, mounted workspace.")
    if not path.is_dir() or not os.access(path, os.R_OK | os.X_OK):
        raise ValueError("Workspace must be an accessible directory.")
    return path


async def switch_conversation_workspace(
    conversation_service,
    conversation_id: UUID,
    working_dir: str,
    registered_workspaces: tuple[str, ...] | list[str] = (),
) -> str | None:
    """Rebuild an idle conversation runtime with a different mounted workspace.

    The SDK wires workspace paths into the conversation and its tools at runtime,
    so changing metadata alone would leave commands pointed at the old directory.
    Close and reload the idle runtime around the persisted workspace update.
    """
    target = resolve_configured_workspace(working_dir, registered_workspaces)
    event_services = conversation_service._event_services
    if event_services is None:
        raise ValueError("OpenHands is not accepting conversation updates.")
    if (
        conversation_id not in event_services
        and conversation_id not in conversation_service._conversation_records
    ):
        return None

    async with conversation_service._conversation_lifecycle(conversation_id):
        event_service = await conversation_service._get_or_load_event_service_locked(
            conversation_id
        )
        if event_service is None:
            return None

        async with event_service._run_lock:
            state = await event_service.get_state()
            run_task = event_service._run_task
            goal_task = event_service._goal_loop_task
            active_run = run_task is not None and not run_task.done()
            active_goal = goal_task is not None and not goal_task.done()
            if (
                active_run
                or active_goal
                or event_service._rerun_requested
                or event_service._acp_internal_rerun_requested
                or state.execution_status
                in {
                    ConversationExecutionStatus.RUNNING,
                    ConversationExecutionStatus.WAITING_FOR_CONFIRMATION,
                    ConversationExecutionStatus.DELETING,
                }
            ):
                raise WorkspaceSwitchBusy(
                    "Pause or finish the agent before changing this conversation’s workspace."
                )

            old_stored = event_service.stored
            old_path = Path(old_stored.workspace.working_dir).resolve()
            if old_path == target:
                return str(target)
            new_stored = old_stored.model_copy(
                update={
                    "workspace": LocalWorkspace(working_dir=target),
                    "updated_at": utc_now(),
                }
            )
            record = conversation_service._conversation_records.get(conversation_id)
            try:
                await event_service.save_meta(new_stored)
                if record is not None:
                    record.stored = new_stored
                    record.cached_info = None
                try:
                    await event_service.close_connections(
                        1012, "Workspace changed; reconnect to continue."
                    )
                except Exception:
                    # Runtime teardown below still closes the subscriber and
                    # lets the Canvas reconnect against the replacement service.
                    pass
                await event_service.close()
                event_services.pop(conversation_id, None)
                replacement = await conversation_service._get_or_load_event_service_locked(
                    conversation_id
                )
                if replacement is None:
                    raise RuntimeError("OpenHands could not reload the conversation runtime.")
                state = await replacement.get_state()
                if Path(replacement.stored.workspace.working_dir).resolve() != target:
                    raise RuntimeError("OpenHands reloaded a different workspace.")
                return str(target)
            except BaseException:
                # Keep the old workspace usable if runtime startup at the new
                # path fails. The closed EventService can still persist meta.
                if event_service.stored.workspace.working_dir != old_stored.workspace.working_dir:
                    try:
                        await event_service.save_meta(old_stored)
                    except Exception:
                        pass
                if record is not None:
                    record.stored = old_stored
                    record.cached_info = None
                event_services.pop(conversation_id, None)
                try:
                    await conversation_service._get_or_load_event_service_locked(
                        conversation_id
                    )
                except Exception:
                    pass
                raise
