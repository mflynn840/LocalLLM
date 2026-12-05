"""Isolated storage and validation tests for persistent project memories."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from tests.support import load_repo_module


store = load_repo_module("memory_store_tests", "services", "memory-mcp", "app", "store.py")


class MemoryStoreTests(unittest.TestCase):
    def test_scope_and_source_path_guards(self):
        for scope in ("", "a/b", "a" * 65, "space here"):
            with self.subTest(scope=scope), self.assertRaises(ValueError):
                store._validate_scope(scope)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            file = root / "src/app.py"
            file.write_bytes(b"print('safe')\n")
            expected = hashlib.sha256(file.read_bytes()).hexdigest()
            with patch.object(store, "WORKSPACE", root):
                self.assertEqual(store.source_hash("src/app.py"), expected)
                for path in ("../escape", "/absolute", ".env", ".env.local", "secret.pem", "keys/private.key", ".git/config"):
                    self.assertIsNone(store.source_hash(path))
                self.assertIsNone(store.source_hash("missing.py"))
                link = root / "src/link.py"
                link.symlink_to(file)
                self.assertIsNone(store.source_hash("src/link.py"))
                with patch.object(store.Path, "open", side_effect=OSError("read raced")):
                    self.assertIsNone(store.source_hash("src/app.py"))

    def test_source_hash_rejects_files_over_two_megabytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "large.bin").write_bytes(b"x" * 2_000_001)
            with patch.object(store, "WORKSPACE", root):
                self.assertIsNone(store.source_hash("large.bin"))

    def test_embed_sends_bounded_utf8_input_and_rejects_bad_responses(self):
        response = MagicMock()
        response.json.return_value = {"data": [{"embedding": [1.0] * store.DIMENSIONS}]}
        with patch.object(store.httpx, "post", return_value=response) as post:
            vector = store._embed("é" * 400)
        self.assertEqual(len(vector), store.DIMENSIONS)
        self.assertEqual(len(post.call_args.kwargs["json"]["input"].encode()), 300)
        bad_response = MagicMock()
        bad_response.json.return_value = {"data": [{"embedding": [0.0]}]}
        with patch.object(store.httpx, "post", return_value=bad_response), self.assertRaisesRegex(RuntimeError, "expected"):
            store._embed("text")
        failure = MagicMock()
        failure.raise_for_status.side_effect = store.httpx.HTTPError("unavailable")
        with patch.object(store.httpx, "post", return_value=failure), self.assertRaises(store.httpx.HTTPError):
            store._embed("text")

    def test_collection_is_created_once_under_lock(self):
        client = MagicMock()
        client.collection_exists.side_effect = [False, True]
        with patch.object(store, "client", client):
            store._ensure_collection()
            store._ensure_collection()
        client.create_collection.assert_called_once()
        args = client.create_collection.call_args.kwargs
        self.assertEqual(args["collection_name"], store.COLLECTION)
        self.assertEqual(args["vectors_config"].size, store.DIMENSIONS)

    def test_project_filter_always_scopes_queries(self):
        condition = store.models.FieldCondition(key="kind", match=store.models.MatchValue(value="decision"))
        result = store.project_filter(condition)
        self.assertEqual(result.must[0].key, "project_id")
        self.assertEqual(result.must[0].match.value, store.PROJECT)
        self.assertIs(result.must[1], condition)

    def test_save_validates_payload_and_checkpoint_scope(self):
        invalid = (
            ("", "project", None, "decision", None),
            ("x" * 5001, "project", None, "decision", None),
            ("content", "bad/scope", None, "decision", None),
            ("content", "project", ["x"] * 13, "decision", None),
            ("content", "project", ["x" * 65], "decision", None),
            ("content", "project", None, "unknown", None),
            ("content", "project", None, "checkpoint", None),
        )
        for content, scope, tags, kind, evidence in invalid:
            with self.subTest(kind=kind, scope=scope), self.assertRaises(ValueError):
                store.save_memory(content, scope, tags, kind=kind, evidence=evidence)
        with self.assertRaisesRegex(ValueError, "Evidence"):
            store.save_memory("content", evidence="x" * 501)
        with self.assertRaisesRegex(ValueError, "current workspace-relative"):
            store.save_memory("fact", kind="repo_fact", source_path="missing.py", source_sha256="bad")
        with self.assertRaisesRegex(ValueError, "current workspace-relative"):
            store.save_memory("fact", source_path="file.py", source_sha256=None)

    def test_save_is_deterministic_and_memory_keys_update_one_record(self):
        client = MagicMock()
        with patch.object(store, "client", client), patch.object(store, "_ensure_collection"), \
             patch.object(store, "_embed", return_value=[0.0] * store.DIMENSIONS):
            first = store.save_memory(" keep this ", "project", ["tag"], evidence="verified")
            same = store.save_memory("keep this", "project", ["tag"], evidence="new evidence")
            keyed = store.save_memory("old content", "decisions", memory_key="release")
            updated = store.save_memory("new content", "decisions", memory_key="release")
        self.assertEqual(first, same)
        self.assertEqual(keyed, updated)
        self.assertEqual(client.upsert.call_count, 4)
        payload = client.upsert.call_args.kwargs["points"][0].payload
        self.assertEqual(payload["memory_key"], "release")
        self.assertEqual(payload["content"], "new content")

    def test_save_requires_matching_repo_evidence_and_sets_checkpoint_expiry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "fact.py"
            source.write_text("current source")
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            client = MagicMock()
            with patch.object(store, "WORKSPACE", root), patch.object(store, "client", client), \
                 patch.object(store, "_ensure_collection"), patch.object(store, "_embed", return_value=[0.0] * store.DIMENSIONS):
                with self.assertRaisesRegex(ValueError, "current workspace-relative"):
                    store.save_memory("fact", kind="repo_fact", source_path="fact.py", source_sha256="wrong")
                store.save_memory("fact", kind="repo_fact", source_path="fact.py", source_sha256=digest)
                store.save_memory("checkpoint", scope="task-1", kind="checkpoint")
        fact_payload = client.upsert.call_args_list[0].kwargs["points"][0].payload
        checkpoint_payload = client.upsert.call_args_list[1].kwargs["points"][0].payload
        self.assertEqual(fact_payload["source_sha256"], digest)
        from datetime import datetime
        created = datetime.fromisoformat(checkpoint_payload["created_at"]).timestamp()
        self.assertAlmostEqual(checkpoint_payload["expires_at"] - created, 7 * 86400, delta=1)

    def test_search_validates_query_clamps_results_and_filters_stale_facts(self):
        with patch.object(store, "client", MagicMock()), patch.object(store, "_ensure_collection"), \
             patch.object(store, "_embed", return_value=[1.0] * store.DIMENSIONS), \
             patch.object(store, "source_hash", side_effect=lambda path: "good" if path == "valid.py" else "changed"):
            for query in ("", "x" * 2001):
                with self.assertRaises(ValueError):
                    store.search_memories(query)
            client = store.client
            client.query_points.return_value.points = [
                SimpleNamespace(id=uuid.uuid4(), score=0.9, payload={"project_id": store.PROJECT, "content": "fresh"}),
                SimpleNamespace(id=uuid.uuid4(), score=0.8, payload={"source_path": "stale.py", "source_sha256": "old", "content": "stale"}),
                SimpleNamespace(id=uuid.uuid4(), score=0.7, payload={"source_path": "valid.py", "source_sha256": "good", "content": "verified"}),
            ]
            result = store.search_memories(" query ", limit=50)
        self.assertEqual([item["content"] for item in result], ["fresh", "verified"])
        self.assertNotIn("project_id", result[0])
        self.assertEqual(client.query_points.call_args.kwargs["limit"], 30)
        query_filter = client.query_points.call_args.kwargs["query_filter"]
        self.assertEqual(query_filter.must_not[1].key, "kind")

    def test_search_named_scope_includes_task_checkpoints_and_stops_at_limit(self):
        client = MagicMock()
        client.query_points.return_value.points = [
            SimpleNamespace(id="one", score=1, payload={"scope": "task-1"}),
            SimpleNamespace(id="two", score=0.5, payload={"scope": "task-1"}),
        ]
        with patch.object(store, "client", client), patch.object(store, "_ensure_collection"), \
             patch.object(store, "_embed", return_value=[0.0] * store.DIMENSIONS):
            result = store.search_memories("task", scope="task-1", limit=1)
        self.assertEqual(len(result), 1)
        query_filter = client.query_points.call_args.kwargs["query_filter"]
        self.assertEqual([condition.key for condition in query_filter.must], ["project_id", "scope"])
        self.assertEqual(len(query_filter.must_not), 1)

    def test_forget_validates_uuid_and_deletes_only_from_project(self):
        client = MagicMock()
        memory_id = str(uuid.uuid4())
        with patch.object(store, "client", client), patch.object(store, "_ensure_collection"):
            with self.assertRaisesRegex(ValueError, "UUID"):
                store.forget_memory("not-a-uuid")
            store.forget_memory(memory_id)
        selector = client.delete.call_args.kwargs["points_selector"]
        self.assertEqual(selector.filter.must[0].match.value, store.PROJECT)
        self.assertEqual(selector.filter.must[1].has_id, [memory_id])


if __name__ == "__main__":
    unittest.main()
