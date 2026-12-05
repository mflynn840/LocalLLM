"""Run MCP module entrypoints with transports mocked to avoid opening sockets."""

from __future__ import annotations

import runpy
import unittest
from pathlib import Path
from unittest.mock import patch

from mcp.server.fastmcp import FastMCP

from tests.support import REPO_ROOT


class MCPEntypointTests(unittest.TestCase):
    def test_file_editor_and_repo_context_servers_start_streamable_http(self):
        paths = (
            REPO_ROOT / "services/file-edit-mcp/server.py",
            REPO_ROOT / "services/repo-context-mcp/server.py",
        )
        for path in paths:
            with self.subTest(path=path), patch.object(FastMCP, "run") as run:
                runpy.run_path(str(path), run_name="__main__")
            run.assert_called_once_with(transport="streamable-http")

    def test_search_server_entrypoint_starts_streamable_http(self):
        path = REPO_ROOT / "services/web-tools/app/search_mcp.py"
        with patch.object(FastMCP, "run") as run:
            runpy.run_path(str(path), run_name="__main__")
        run.assert_called_once_with(transport="streamable-http")


if __name__ == "__main__":
    unittest.main()
