"""Unit tests for read-only repository evidence and semantic search tools."""

from __future__ import annotations

import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from tests.support import load_repo_module


repo = load_repo_module("repo_context_tests", "services", "repo-context-mcp", "server.py")


def files_for(**files):
    return {name: ("sha-" + name, text.splitlines()) for name, text in files.items()}


class RepoSnapshotTests(unittest.TestCase):
    def test_git_uses_safe_directory_and_bounded_timeout(self):
        result = subprocess.CompletedProcess([], 0, stdout="ok", stderr="")
        with patch.object(repo, "ROOT", Path("/workspace")), patch.object(repo.subprocess, "run", return_value=result) as run:
            self.assertIs(repo.git("status", "--short"), result)
        command = run.call_args.args[0]
        self.assertIn("safe.directory=/workspace", command)
        self.assertIn("core.fsmonitor=false", command)
        self.assertEqual(run.call_args.kwargs["timeout"], 15)

    def test_snapshot_requires_git_and_filters_denied_large_binary_and_symlink_files(self):
        with self.assertRaisesRegex(ValueError, "Git checkout"):
            with patch.object(repo, "git", return_value=subprocess.CompletedProcess([], 1, stdout="", stderr="")):
                repo.snapshot()

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "safe.py").write_text("print('safe')\n")
            (root / "binary.dat").write_bytes(b"binary\0data")
            (root / "invalid.txt").write_bytes(b"\xff")
            (root / "large.txt").write_bytes(b"x" * (repo.MAX_FILE_BYTES + 1))
            (root / "secret.pem").write_text("secret")
            (root / "link.py").symlink_to(root / "safe.py")
            listing = "\0".join((
                "safe.py", "binary.dat", "invalid.txt", "large.txt", "secret.pem",
                "link.py", ".env", "runtime/file", "client/compose.yaml",
                "config/openhands-skills-archive/old/SKILL.md", "",
            ))
            responses = [
                subprocess.CompletedProcess([], 0, stdout=listing, stderr=""),
                subprocess.CompletedProcess([], 0, stdout="head\n", stderr=""),
            ]
            with patch.object(repo, "ROOT", root), patch.object(repo, "git", side_effect=responses):
                revision, files = repo.snapshot()
        self.assertEqual(revision, "head")
        self.assertEqual(list(files), ["safe.py"])
        self.assertEqual(files["safe.py"][1], ["print('safe')"])

    def test_evidence_and_compose_service_excerpt_extract_bounded_context(self):
        lines = [
            "services:", "  api:", "    image: local/api", "    volumes:",
            "      - ./data:/data", "    environment:", "      KEY: value", "volumes:",
        ]
        excerpt = repo.compose_service_excerpt("compose.yaml", lines, 2, 5)
        self.assertEqual([item["text"].strip() for item in excerpt], [
            "api:", "image: local/api", "volumes:", "- ./data:/data",
        ])
        self.assertIsNone(repo.compose_service_excerpt("compose.yaml", lines, 0, 1))
        self.assertIsNone(repo.compose_service_excerpt("README.md", lines, 2, 5))
        hit = repo.evidence("README.md", "digest", ["one", "two"], 0, 2, "head")
        self.assertEqual((hit["start_line"], hit["end_line"], hit["head_revision"]), (1, 2, "head"))
        self.assertEqual(len(repo.evidence("x", "x", ["z" * 2000], 0, 1, None)["excerpt"]), 1800)

    def test_compose_excerpt_rejects_other_sections_and_caps_returned_fields(self):
        unrelated = ["volumes:", "  api:", "    image: local/api", "    volumes:", "      - ./data:/data"]
        self.assertIsNone(repo.compose_service_excerpt("compose.yml", unrelated, 2, 5))
        self.assertIsNone(repo.compose_service_excerpt("compose.yml", ["volumes:"], 0, 1))
        self.assertIsNone(repo.compose_service_excerpt("compose.yml", ["services:", "  api:"], 0, 2))
        lines = ["services:", "  api:", "    image: local/api", "    volumes:"]
        lines.extend(f"      - ./data-{index}:/data-{index}" for index in range(20))
        result = repo.compose_service_excerpt("docker-compose.yml", lines, 1, len(lines))
        self.assertEqual(len(result), 14)

    def test_chunking_splits_markdown_sections_code_definitions_and_long_sections(self):
        items = files_for(**{
            "README.md": "# First\n" + "\n".join(f"line {i}" for i in range(40)) + "\n## Last\nend",
            "module.py": "header\ndef one():\n" + "\n".join(f"    line_{i}()" for i in range(20)) + "\nclass Two:\n    pass",
        })
        chunks = list(repo.chunks(items))
        self.assertTrue(any(key[0] == "README.md" for key, _ in chunks))
        self.assertTrue(any("def one" in text for key, text in chunks if key[0] == "module.py"))
        self.assertTrue(all(len(text.splitlines()) <= 18 for _, text in chunks))

    def test_embedding_sorts_results_by_index_and_rejects_count_mismatch(self):
        response = MagicMock()
        response.json.return_value = {"data": [
            {"index": 1, "embedding": [2]}, {"index": 0, "embedding": [1]},
        ]}
        with patch.object(repo.httpx, "post", return_value=response):
            self.assertEqual(repo.embed(["a", "b"]), [[1], [2]])
        response.json.return_value = {"data": [{"index": 0, "embedding": [1]}]}
        with patch.object(repo.httpx, "post", return_value=response), self.assertRaisesRegex(ValueError, "count mismatch"):
            repo.embed(["a", "b"])
        with patch.object(repo.httpx, "post", side_effect=repo.httpx.HTTPError("down")), self.assertRaises(repo.httpx.HTTPError):
            repo.embed(["a"])

    def test_refresh_caches_only_available_vectors_and_stops_after_bad_batch(self):
        old_key = ("old.py", "old", 0, 1)
        new_key = ("new.py", "new", 0, 1)
        missing_key = ("missing.py", "missing", 0, 1)
        repo.vectors = {old_key: [9.0]}
        with patch.object(repo, "embed", return_value=[[1.0], [2.0]]):
            repo.refresh([(old_key, "old"), (new_key, "new"), (missing_key, "missing")])
        self.assertEqual(repo.vectors, {old_key: [9.0], new_key: [1.0], missing_key: [2.0]})
        with patch.object(repo, "embed", side_effect=ValueError("bad embedding")):
            repo.refresh([(new_key, "new"), (("other", "x", 0, 1), "x")])
        self.assertEqual(set(repo.vectors), {new_key})
        self.assertEqual(repo.similarity([1, 0], [1, 0]), 1)
        self.assertEqual(repo.similarity([0, 0], [1, 0]), 0)


class RepoToolTests(unittest.TestCase):
    def setUp(self):
        repo.vectors = {}
        repo.pending = SimpleNamespace(done=lambda: False)

    def test_repo_search_validates_terms_and_returns_exact_evidence(self):
        self.assertEqual(repo.repo_search("  `  ")["status"], "invalid_input")
        self.assertEqual(repo.repo_search("x" * 301)["status"], "invalid_input")
        fixture = files_for(**{"src/main.py": "def useful():\n    return 'needle'\n", "docs/needle.md": "# needle\ntext"})
        with patch.object(repo, "snapshot", return_value=("head", fixture)):
            result = repo.repo_search("needle", limit=50)
            miss = repo.repo_search("absent")
        self.assertEqual(result["status"], "ok")
        self.assertLessEqual(len(result["hits"]), 10)
        self.assertEqual(result["semantic"], "not_requested")
        self.assertEqual(miss["status"], "no_match")
        self.assertIn("hint", miss)

    def test_repo_search_normalizes_compose_names_and_attaches_service_lines(self):
        compose = "services:\n  api:\n    image: local/api\n    volumes:\n      - ./data:/data\n"
        fixture = files_for(**{"compose.yaml": compose, "services/compose.yml": compose})
        with patch.object(repo, "snapshot", return_value=("head", fixture)):
            result = repo.repo_search("compose.yaml")
        self.assertEqual(result["status"], "ok")
        self.assertTrue(any("compose_service_lines" in item for item in result["hits"]))

    def test_repo_search_scores_root_compose_service_headers_and_bounds_duplicate_hits(self):
        fixture = files_for(**{
            "compose.yaml": "services:\n  api:\n    image: local/api\n",
            "services/compose.yaml": "services:\n  api:\n    image: local/api\n",
            "src/repeated.py": "\n".join("needle" for _ in range(6)),
        })
        with patch.object(repo, "snapshot", return_value=("head", fixture)):
            root = repo.repo_search("services")
            duplicates = repo.repo_search("needle", limit=10)
        self.assertTrue(root["hits"])
        self.assertEqual(root["hits"][0]["path"], "compose.yaml")
        self.assertLessEqual(sum(hit["path"] == "src/repeated.py" for hit in duplicates["hits"]), 4)

    def test_repo_search_caps_rankings_and_semantic_chunk_collection(self):
        many = files_for(**{f"src/file-{index}.py": "needle" for index in range(61)})
        with patch.object(repo, "snapshot", return_value=("head", many)):
            result = repo.repo_search("needle", limit=10)
        self.assertEqual(len(result["hits"]), 10)

        one = files_for(**{"large.py": "\n".join("line" for _ in range(100))})
        repo.pending = SimpleNamespace(done=lambda: True)
        submitted = SimpleNamespace(done=lambda: False)
        with patch.object(repo, "MAX_CHUNKS", 3), \
             patch.object(repo, "snapshot", return_value=("head", one)), \
             patch.object(repo.worker, "submit", return_value=submitted) as submit:
            repo.repo_search("alpha beta", mode="hybrid")
        submit.assert_called_once()
        self.assertIs(repo.pending, submitted)

        root_file = files_for(**{"settings.toml": "alpha and semantic search configuration"})
        with patch.object(repo, "snapshot", return_value=("head", root_file)), \
             patch.object(repo, "embed", return_value=[]):
            repo.repo_search("alpha semantic", mode="hybrid")

    def test_repo_search_applies_client_scopes_on_deployment_checkout(self):
        fixture = files_for(**{
            "scripts/openhands/configure-openhands-defaults.sh": "marker",
            "client/compose.yaml": "client marker", "client/readme.md": "client marker",
            "compose.yaml": "backend marker", "README.md": "backend marker",
        })
        with patch.object(repo, "snapshot", return_value=("head", fixture)):
            client = repo.repo_search("marker", scope="client")
            active = repo.repo_search("marker", scope="active")
            inferred_client = repo.repo_search("client/marker", scope="active")
            all_files = repo.repo_search("marker", scope="all")
        self.assertEqual(client["scope"], "client")
        self.assertTrue(all(hit["path"].startswith("client/") for hit in client["hits"]))
        self.assertTrue(all(not hit["path"].startswith("client/") for hit in active["hits"]))
        self.assertEqual(inferred_client["scope"], "client")
        self.assertIn("client/compose.yaml", {hit["path"] for hit in all_files["hits"]})

    def test_hybrid_search_reports_warming_ready_and_unavailable_states(self):
        fixture = files_for(**{"src/alpha.py": "def semantic_search():\n    return 1\n"})
        with patch.object(repo, "snapshot", return_value=("head", fixture)), patch.object(repo.worker, "submit"):
            warming = repo.repo_search("semantic search", mode="hybrid")
        self.assertEqual(warming["semantic"], "warming")

        key = next(iter(repo.chunks(fixture)))[0]
        repo.vectors = {key: [1.0, 0.0]}
        with patch.object(repo, "snapshot", return_value=("head", fixture)), patch.object(repo, "embed", return_value=[[1.0, 0.0]]):
            ready = repo.repo_search("semantic search", mode="hybrid")
        self.assertEqual(ready["semantic"], "ready")

        with patch.object(repo, "snapshot", return_value=("head", fixture)), patch.object(repo, "embed", side_effect=ValueError("bad")):
            unavailable = repo.repo_search("semantic search", mode="hybrid")
        self.assertEqual(unavailable["semantic"], "unavailable")

        repo.vectors = {}
        with patch.object(repo, "snapshot", return_value=("head", fixture)):
            no_match = repo.repo_search("never appears", mode="hybrid")
        self.assertEqual(no_match["status"], "no_match")
        self.assertIn("Try a distinctive", no_match["hint"])

    def test_symbol_lookup_handles_python_javascript_bad_source_and_no_match(self):
        self.assertEqual(repo.symbol_lookup("bad name")["status"], "invalid_input")
        fixture = files_for(**{
            "src/good.py": "def target():\n    return target\n",
            "src/bad.py": "def broken(:\ntarget = 1",
            "src/app.ts": "export async function target() {}\nconst caller = target;",
            "src/empty.txt": "nothing",
        })
        with patch.object(repo, "snapshot", return_value=("head", fixture)):
            result = repo.symbol_lookup("target", limit=100)
            absent = repo.symbol_lookup("missing")
        self.assertEqual(result["status"], "ok")
        self.assertGreaterEqual(len(result["definitions"]), 2)
        self.assertEqual(absent["status"], "no_match")

    def test_docs_lookup_validates_versions_and_reports_release_retrieval_states(self):
        self.assertEqual(repo.docs_lookup("not a package")["status"], "invalid_input")
        self.assertEqual(repo.docs_lookup("httpx", "latest")["status"], "invalid_input")
        fixture = files_for(**{"requirements.txt": "httpx>=0.27\nother==1.0.0", "README.md": "httpx docs"})
        with patch.object(repo, "snapshot", return_value=("head", fixture)):
            no_version = repo.docs_lookup("httpx")
            unknown = repo.docs_lookup("unknown-package", "1.2.3")
        self.assertEqual(len(no_version["declarations"]), 1)
        self.assertIn("hint", no_version)
        self.assertIsNone(unknown["official_releases"])

        with patch.object(repo, "snapshot", return_value=("head", fixture)), \
             patch.dict(repo.os.environ, {"WEB_LOADER_API_KEY": "secret", "ENABLE_WEB_SEARCH": "false"}):
            disabled = repo.docs_lookup("httpx", "0.28.1")
        self.assertEqual(disabled["release_status"], "web_disabled")

        class StreamResponse:
            def __init__(self, payload):
                self.payload = payload

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def raise_for_status(self):
                return None

            def iter_bytes(self):
                return iter([self.payload])

        response = StreamResponse(b'[{"page_content":"release notes"}]')
        with patch.object(repo, "snapshot", return_value=("head", fixture)), \
             patch.dict(repo.os.environ, {"WEB_LOADER_API_KEY": "secret", "ENABLE_WEB_SEARCH": "true"}), \
             patch.object(repo.httpx, "stream", return_value=response):
            retrieved = repo.docs_lookup("httpx", "0.28.1")
        self.assertEqual(retrieved["release_status"], "retrieved")

        response = StreamResponse(b'[]')
        with patch.object(repo, "snapshot", return_value=("head", fixture)), \
             patch.dict(repo.os.environ, {"WEB_LOADER_API_KEY": "secret", "ENABLE_WEB_SEARCH": "true"}), \
             patch.object(repo.httpx, "stream", return_value=response):
            unavailable = repo.docs_lookup("httpx", "0.28.1")
        self.assertEqual(unavailable["release_status"], "unavailable")

        response = StreamResponse(b"123456")
        with patch.object(repo, "snapshot", return_value=("head", fixture)), \
             patch.dict(repo.os.environ, {"WEB_LOADER_API_KEY": "secret", "ENABLE_WEB_SEARCH": "true"}), \
             patch.object(repo, "MAX_WEB_LOADER_RESPONSE_BYTES", 5), \
             patch.object(repo.httpx, "stream", return_value=response):
            limited = repo.docs_lookup("httpx", "0.28.1")
        self.assertEqual(limited["release_status"], "unavailable")

    def test_check_changes_handles_syntax_git_status_diff_and_timeout(self):
        fixture = files_for(**{"good.py": "x = 1", "bad.py": "def broken(:", "notes.txt": "text"})
        with patch.object(repo, "snapshot", return_value=("head", fixture)):
            syntax = repo.check_changes("python_syntax")
        self.assertEqual(syntax["status"], "failed")
        self.assertIn("bad.py", syntax["output"])
        with patch.object(repo, "snapshot", return_value=("head", files_for(**{"good.py": "x = 1"}))):
            self.assertEqual(repo.check_changes("python_syntax")["status"], "ok")

        result = subprocess.CompletedProcess([], 0, stdout="clean", stderr="")
        with patch.object(repo, "git", return_value=result) as git:
            status = repo.check_changes("status")
            diff = repo.check_changes("diff_check")
        self.assertEqual(status["status"], "ok")
        self.assertEqual(git.call_args_list[0].args[0], "status")
        self.assertEqual(diff["status"], "ok")

        failure = subprocess.CompletedProcess([], 2, stdout="", stderr="whitespace error")
        with patch.object(repo, "git", return_value=failure):
            self.assertEqual(repo.check_changes("status")["status"], "failed")
        with patch.object(repo, "git", side_effect=subprocess.TimeoutExpired("git", 15)):
            self.assertEqual(repo.check_changes("status")["status"], "timeout")


if __name__ == "__main__":
    unittest.main()
