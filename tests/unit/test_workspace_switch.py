"""Unit tests for idle conversation workspace runtime replacement."""

from __future__ import annotations

import asyncio
import contextlib
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from enum import Enum

from tests.support import load_repo_module


class ExecutionStatus(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    WAITING_FOR_CONFIRMATION = "waiting_for_confirmation"
    DELETING = "deleting"


class LocalWorkspace:
    def __init__(self, *, working_dir):
        self.working_dir = str(working_dir)


class FakeStored:
    def __init__(self, workspace, updated_at=None):
        self.workspace = workspace
        self.updated_at = updated_at

    def model_copy(self, *, update):
        return FakeStored(
            update.get("workspace", self.workspace),
            update.get("updated_at", self.updated_at),
        )


def load_workspace_switch_module():
    modules = {}
    for name in (
        "openhands",
        "openhands.agent_server",
        "openhands.sdk",
        "openhands.sdk.conversation",
        "openhands.sdk.workspace",
    ):
        module = types.ModuleType(name)
        module.__path__ = []
        modules[name] = module
    utils = types.ModuleType("openhands.agent_server.utils")
    utils.utc_now = lambda: "updated"
    state = types.ModuleType("openhands.sdk.conversation.state")
    state.ConversationExecutionStatus = ExecutionStatus
    workspace = types.ModuleType("openhands.sdk.workspace")
    workspace.LocalWorkspace = LocalWorkspace
    modules.update({
        "openhands.agent_server.utils": utils,
        "openhands.sdk.conversation.state": state,
        "openhands.sdk.workspace": workspace,
    })
    with patch.dict(sys.modules, modules):
        return load_repo_module("workspace_switch_tests", "services", "openhands", "workspace_switch.py")


switch_module = load_workspace_switch_module()


class FakeEventService:
    def __init__(self, stored, status=ExecutionStatus.IDLE):
        self.stored = stored
        self.status = status
        self._run_lock = asyncio.Lock()
        self._run_task = None
        self._goal_loop_task = None
        self._rerun_requested = False
        self._acp_internal_rerun_requested = False
        self.closed = False
        self.close_code = None

    def is_open(self):
        return not self.closed

    async def get_state(self):
        return SimpleNamespace(execution_status=self.status)

    async def save_meta(self, stored):
        self.stored = stored

    async def close_connections(self, code, reason):
        self.close_code = (code, reason)

    async def close(self):
        self.closed = True


class FakeConversationService:
    def __init__(self, conversation_id, stored, status=ExecutionStatus.IDLE):
        self._conversation_records = {
            conversation_id: SimpleNamespace(stored=stored, cached_info="cached")
        }
        self._event_services = {
            conversation_id: FakeEventService(stored, status)
        }

    @contextlib.asynccontextmanager
    async def _conversation_lifecycle(self, conversation_id):
        yield

    async def _get_or_load_event_service_locked(self, conversation_id):
        existing = self._event_services.get(conversation_id)
        if existing is not None and existing.is_open():
            return existing
        record = self._conversation_records.get(conversation_id)
        if record is None:
            return None
        replacement = FakeEventService(record.stored)
        self._event_services[conversation_id] = replacement
        return replacement


class WorkspaceSwitchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.first = self.root / "first"
        self.second = self.root / "second"
        self.unmounted = self.root / "unmounted"
        self.first.mkdir()
        self.second.mkdir()
        self.unmounted.mkdir()
        self.env = patch.dict(os.environ, {
            "OPENHANDS_HOST_WORKSPACE_PATH": str(self.first),
            "OPENHANDS_WORKSPACE_PATH": str(self.first),
            "OPENHANDS_UNITY_PROJECT_PATH": str(self.second),
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(self.temp.cleanup)

    def test_switches_persisted_workspace_and_reloads_runtime(self):
        conversation_id = "conversation"
        stored = FakeStored(LocalWorkspace(working_dir=self.first))
        service = FakeConversationService(conversation_id, stored)
        old_service = service._event_services[conversation_id]

        applied = asyncio.run(switch_module.switch_conversation_workspace(
            service, conversation_id, str(self.second)
        ))

        self.assertEqual(applied, str(self.second))
        self.assertTrue(old_service.closed)
        self.assertEqual(old_service.close_code[0], 1012)
        replacement = service._event_services[conversation_id]
        self.assertIsNot(replacement, old_service)
        self.assertEqual(replacement.stored.workspace.working_dir, str(self.second))
        self.assertEqual(service._conversation_records[conversation_id].stored.workspace.working_dir, str(self.second))
        self.assertIsNone(service._conversation_records[conversation_id].cached_info)

    def test_refuses_switch_while_agent_is_running(self):
        conversation_id = "conversation"
        stored = FakeStored(LocalWorkspace(working_dir=self.first))
        service = FakeConversationService(conversation_id, stored, ExecutionStatus.RUNNING)
        old_service = service._event_services[conversation_id]

        with self.assertRaisesRegex(switch_module.WorkspaceSwitchBusy, "Pause or finish"):
            asyncio.run(switch_module.switch_conversation_workspace(
                service, conversation_id, str(self.second)
            ))

        self.assertFalse(old_service.closed)
        self.assertEqual(old_service.stored.workspace.working_dir, str(self.first))

    def test_rejects_unmounted_workspaces(self):
        with self.assertRaisesRegex(ValueError, "configured, mounted workspace"):
            switch_module.resolve_configured_workspace(str(self.unmounted))

    def test_allows_an_explicitly_registered_folder_inside_a_mounted_root(self):
        nested = self.first / "chosen-subfolder"
        nested.mkdir()
        self.assertEqual(
            switch_module.resolve_configured_workspace(str(nested), [str(nested)]),
            nested.resolve(),
        )
        with self.assertRaisesRegex(ValueError, "configured, mounted workspace"):
            switch_module.resolve_configured_workspace(str(nested))

    def test_rejects_registered_folder_outside_every_mounted_root(self):
        with self.assertRaisesRegex(ValueError, "configured, mounted workspace"):
            switch_module.resolve_configured_workspace(str(self.unmounted), [str(self.unmounted)])


if __name__ == "__main__":
    unittest.main()
