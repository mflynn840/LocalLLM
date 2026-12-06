"""Verify OpenHands discovers and invokes the vendored Papers With Code MCP."""

from __future__ import annotations

import os
import shutil
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.support import REPO_ROOT

try:
    from openhands.sdk import Agent, Conversation, LLM
    from openhands.sdk.mcp import MCPServer
    from openhands.sdk.mcp.definition import MCPToolAction
except ImportError:
    Agent = Conversation = LLM = MCPServer = MCPToolAction = None

sys.path.insert(0, str(REPO_ROOT / "services/openhands"))
from skill_selection import select_mcp_servers  # noqa: E402


PAPERSWITHCODE_SOURCE = (
    REPO_ROOT / "services/openhands/third_party/mcp-paperswithcode/upstream/src"
)
PROBE_SERVER = REPO_ROOT / "tests/fixtures/paperswithcode_mcp_openhands_server.py"
UV_BIN = shutil.which("uv")


@unittest.skipIf(Agent is None, "Requires the native OpenHands SDK environment")
@unittest.skipIf(UV_BIN is None, "Requires uv to install the locked vendored MCP environment")
class OpenHandsPapersWithCodeMCPIntegrationTests(unittest.TestCase):
    def test_agent_discovers_and_calls_a_vendored_paperswithcode_tool(self):
        llm = LLM(
            model="openai/local-model",
            api_key="local-test-key",
            max_input_tokens=32768,
            max_output_tokens=2048,
        )
        with tempfile.TemporaryDirectory(prefix="openhands-paperswithcode-mcp-") as temp_root:
            temp_path = Path(temp_root)
            server_environment = temp_path / "server-env"
            install_env = os.environ.copy()
            install_env["UV_PROJECT_ENVIRONMENT"] = str(server_environment)
            install = subprocess.run(
                [
                    UV_BIN,
                    "sync",
                    "--python",
                    sys.executable,
                    "--project",
                    str(PAPERSWITHCODE_SOURCE.parent),
                    "--locked",
                    "--no-dev",
                ],
                cwd=REPO_ROOT,
                env=install_env,
                capture_output=True,
                text=True,
                timeout=180,
                check=False,
            )
            self.assertEqual(install.returncode, 0, install.stdout + install.stderr)

            server = MCPServer(
                transport="stdio",
                command=str(server_environment / "bin/python"),
                args=[str(PROBE_SERVER)],
                env={"PAPERSWITHCODE_MCP_SOURCE": str(PAPERSWITHCODE_SOURCE)},
                timeout=180,
            )
            selected = select_mcp_servers(
                {"paperswithcode": server},
                "Search Papers With Code papers about MCP agents",
                [],
            )
            self.assertIn("paperswithcode", selected)

            workspace = temp_path / "workspace"
            workspace.mkdir()
            conversation = Conversation(
                Agent(llm=llm, tools=[], mcp_config=selected),
                workspace=workspace,
                visualizer=None,
                max_iteration_per_run=1,
            )
            try:
                conversation.send_message(
                    "Initialize the Papers With Code MCP tools; do not call an LLM."
                )
                self.assertIn("search_papers", conversation.agent.tools_map)
                observation = conversation.execute_tool(
                    "search_papers",
                    MCPToolAction(data={"title": "OpenHands MCP agents"}),
                )
                self.assertFalse(observation.is_error, str(observation))
                texts = [getattr(block, "text", "") for block in observation.content]
                self.assertTrue(
                    any("OpenHands MCP integration paper" in text for text in texts),
                    texts,
                )
                self.assertTrue(any("OpenHands MCP agents" in text for text in texts), texts)
            finally:
                conversation.close()


if __name__ == "__main__":
    unittest.main()
