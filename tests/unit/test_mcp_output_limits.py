"""Keep local tool results small enough for the configured model context."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.support import load_repo_module


file_output = load_repo_module("file_mcp_output_limits", "services", "file-edit-mcp", "mcp_output.py")
repo_output = load_repo_module("repo_mcp_output_limits", "services", "repo-context-mcp", "mcp_output.py")
web_output = load_repo_module("web_mcp_output_limits", "services", "web-tools", "app", "output_budget.py")
file_edit = load_repo_module("file_edit_output_limits", "services", "file-edit-mcp", "server.py")
repo = load_repo_module("repo_output_limits", "services", "repo-context-mcp", "server.py")
search = load_repo_module("search_output_limits", "services", "web-tools", "app", "search_mcp.py")


class SharedOutputBudgetTests(unittest.TestCase):
    def test_first_party_services_share_a_32k_serialized_byte_budget(self):
        self.assertEqual({
            file_output.MAX_MCP_OUTPUT_BYTES,
            repo_output.MAX_MCP_OUTPUT_BYTES,
            web_output.MAX_MCP_OUTPUT_BYTES,
        }, {32_000})

    def test_json_arrays_and_unicode_strings_are_truncated_with_metadata(self):
        value = {"hits": [{"excerpt": "界" * 1800} for _ in range(20)]}
        bounded = file_output.bound_tool_output(value)
        encoded = json.dumps(bounded, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.assertLessEqual(len(encoded), file_output.MAX_MCP_OUTPUT_BYTES)
        self.assertTrue(bounded["output_truncated"])
        self.assertGreater(bounded["omitted_items"], 0)

        text = web_output.bound_tool_output("🐍" * 20_000)
        self.assertLessEqual(len(text.encode("utf-8")), web_output.MAX_MCP_OUTPUT_BYTES)
        self.assertIn("truncated", text)

    def test_file_search_large_results_remain_valid_json_and_report_omissions(self):
        with tempfile.TemporaryDirectory(prefix="mcp-search-output-") as temp:
            root = Path(temp)
            for index in range(120):
                (root / f"match-{index:03}.txt").write_text("needle " + "界" * 240 + "\n")
            with patch.object(file_edit, "resolve_allowed_path", return_value=root), \
                 patch.object(file_edit, "_open_directory",
                              side_effect=lambda _path: os.open(root, os.O_RDONLY | os.O_DIRECTORY)), \
                 patch.object(file_edit, "file_stat", side_effect=lambda path: Path(path).stat()), \
                 patch.object(file_edit, "read_file_bytes",
                              side_effect=lambda path, limit: Path(path).read_bytes()[:limit + 1]):
                raw = file_edit.search_files(str(root), "needle", max_results=120)
        result = json.loads(raw)
        encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.assertLessEqual(len(encoded), file_output.MAX_MCP_OUTPUT_BYTES)
        self.assertTrue(result["output_truncated"])
        self.assertGreater(result["omitted_items"], 0)

    def test_symbol_lookup_large_excerpts_are_bounded_and_annotated(self):
        files = {
            f"module_{index}.py": (f"digest-{index}", ["def needle():", "# " + "界" * 1800])
            for index in range(30)
        }
        with patch.object(repo, "snapshot", return_value=("head", files)):
            result = repo.symbol_lookup("needle", limit=15)
        encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.assertLessEqual(len(encoded), repo_output.MAX_MCP_OUTPUT_BYTES)
        self.assertTrue(result["output_truncated"])
        self.assertGreater(result["omitted_items"], 0)


class SearchResponseBoundsTests(unittest.IsolatedAsyncioTestCase):
    async def test_searx_results_are_byte_bounded_and_report_truncation(self):
        payload = json.dumps({"results": [
            {"title": f"title-{index}", "url": f"https://example.test/{index}", "content": "界" * 9000}
            for index in range(8)
        ]}, ensure_ascii=False).encode("utf-8")

        class Response:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return False

            def raise_for_status(self):
                return None

            async def aiter_bytes(self):
                yield payload

        class Client:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return False

            def stream(self, *_args, **_kwargs):
                return Response()

        with patch.object(search.httpx, "AsyncClient", return_value=Client()):
            raw = await search.search_web("qwen", count=8)
        result = json.loads(raw)
        encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.assertLessEqual(len(encoded), web_output.MAX_MCP_OUTPUT_BYTES)
        self.assertTrue(result["output_truncated"])
        self.assertGreater(result["omitted_items"], 0)

    async def test_searx_body_read_stops_at_configured_byte_ceiling(self):
        payload = b"x" * 8

        class Response:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return False

            def raise_for_status(self):
                return None

            async def aiter_bytes(self):
                yield payload

        class Client:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return False

            def stream(self, *_args, **_kwargs):
                return Response()

        with patch.object(search, "MAX_SEARXNG_RESPONSE_BYTES", 5), \
             patch.object(search.httpx, "AsyncClient", return_value=Client()), \
             self.assertRaisesRegex(ValueError, "1 MB read limit"):
            await search.search_web("qwen")


if __name__ == "__main__":
    unittest.main()
