"""MCP wrapper and operator review CLI coverage for project memory."""

from __future__ import annotations

import contextlib
import io
import json
import runpy
import sys
import types
import unittest
import uuid
from unittest.mock import MagicMock, patch

from tests.support import REPO_ROOT, load_repo_module


store_api = types.ModuleType("app.store")
store_api.COLLECTION = "test_memories"
store_api.PROJECT = "project-hash"
store_api._ensure_collection = MagicMock()
store_api.client = MagicMock()
store_api.forget_memory = MagicMock()
store_api.save_memory = MagicMock(return_value="memory-id")
store_api.search_memories = MagicMock(return_value=[{"content": "decision"}])
app_package = types.ModuleType("app")
app_package.__path__ = []
previous_app = sys.modules.get("app")
previous_store = sys.modules.get("app.store")
sys.modules["app"] = app_package
sys.modules["app.store"] = store_api
try:
    memory_mcp = load_repo_module("memory_mcp_wrapper_tests", "services", "memory-mcp", "app", "mcp_server.py")
    review = load_repo_module("memory_review_cli_tests", "services", "memory-mcp", "app", "review_legacy.py")
finally:
    if previous_app is None:
        sys.modules.pop("app", None)
    else:
        sys.modules["app"] = previous_app
    if previous_store is None:
        sys.modules.pop("app.store", None)
    else:
        sys.modules["app.store"] = previous_store


class MemoryMCPTests(unittest.TestCase):
    def setUp(self):
        store_api.save_memory.reset_mock()
        store_api.save_memory.return_value = "memory-id"
        store_api.search_memories.reset_mock()
        store_api.search_memories.return_value = [{"content": "decision"}]
        store_api.forget_memory.reset_mock()
        store_api.client.reset_mock()
        store_api.client.scroll.side_effect = None

    def test_memory_server_and_legacy_review_cli_entrypoints_start(self):
        root = REPO_ROOT / "services/memory-mcp/app"
        with patch.object(type(memory_mcp.server), "run") as run:
            previous_app = sys.modules.get("app")
            previous_store = sys.modules.get("app.store")
            sys.modules["app"] = app_package
            sys.modules["app.store"] = store_api
            try:
                runpy.run_path(str(root / "mcp_server.py"), run_name="__main__")
            finally:
                if previous_app is None:
                    sys.modules.pop("app", None)
                else:
                    sys.modules["app"] = previous_app
                if previous_store is None:
                    sys.modules.pop("app.store", None)
                else:
                    sys.modules["app.store"] = previous_store
        run.assert_called_once_with(transport="streamable-http")

        store_api.client.scroll.return_value = ([], None)
        with patch.object(review.sys, "argv", ["review-legacy"]):
            previous_app = sys.modules.get("app")
            previous_store = sys.modules.get("app.store")
            sys.modules["app"] = app_package
            sys.modules["app.store"] = store_api
            try:
                with patch.object(review, "_ensure_collection"):
                    runpy.run_path(str(root / "review_legacy.py"), run_name="__main__")
            finally:
                if previous_app is None:
                    sys.modules.pop("app", None)
                else:
                    sys.modules["app"] = previous_app
                if previous_store is None:
                    sys.modules.pop("app.store", None)
                else:
                    sys.modules["app.store"] = previous_store

    def test_search_save_and_forget_wrappers_preserve_tool_arguments(self):
        self.assertEqual(json.loads(memory_mcp.search_project_memory("query", "task", 4)), [{"content": "decision"}])
        store_api.search_memories.assert_called_once_with("query", "task", 4)
        saved = json.loads(memory_mcp.save_project_memory(
            "content", "release", ["tag"], kind="preference", source_path="file.py",
            source_sha256="abc", evidence="verified", memory_key="release-note",
        ))
        self.assertEqual(saved, {"id": "memory-id", "scope": "release", "kind": "preference"})
        store_api.save_memory.assert_called_once_with(
            "content", "release", ["tag"], kind="preference", source_path="file.py",
            source_sha256="abc", evidence="verified", memory_key="release-note",
        )
        self.assertEqual(json.loads(memory_mcp.forget_project_memory("memory-id")), {
            "id": "memory-id", "status": "absent_from_project",
        })
        store_api.forget_memory.assert_called_once_with("memory-id")

    def test_review_legacy_lists_pages_and_adopts_only_explicit_ids(self):
        first_id, second_id = uuid.uuid4(), uuid.uuid4()
        store_api.client.scroll.side_effect = [
            ([types.SimpleNamespace(id=first_id, payload={"content": "old"})], "next"),
            ([types.SimpleNamespace(id=second_id, payload=None)], None),
        ]
        output = io.StringIO()
        with patch.object(review, "_ensure_collection"), \
             patch.object(review.sys, "argv", ["review-legacy"]), \
             contextlib.redirect_stdout(output):
            review.main()
        self.assertIn('"id": "' + str(first_id) + '"', output.getvalue())
        self.assertIn('"id": "' + str(second_id) + '"', output.getvalue())
        self.assertEqual(store_api.client.scroll.call_count, 2)

        store_api.client.count.return_value.count = 1
        with patch.object(review, "_ensure_collection"), \
             patch.object(review.sys, "argv", ["review-legacy", "--adopt", str(first_id)]), \
             contextlib.redirect_stdout(io.StringIO()) as adopted:
            review.main()
        self.assertIn("Adopted 1", adopted.getvalue())
        store_api.client.set_payload.assert_called_once()
        payload = store_api.client.set_payload.call_args.kwargs["payload"]
        self.assertEqual(payload, {"project_id": review.PROJECT, "kind": "decision"})

    def test_review_refuses_unknown_or_already_scoped_ids(self):
        memory_id = uuid.uuid4()
        store_api.client.count.return_value.count = 0
        with patch.object(review, "_ensure_collection"), \
             patch.object(review.sys, "argv", ["review-legacy", "--adopt", str(memory_id)]), \
             self.assertRaises(SystemExit) as error:
            review.main()
        self.assertIn("At least one ID is missing", str(error.exception))


if __name__ == "__main__":
    unittest.main()
