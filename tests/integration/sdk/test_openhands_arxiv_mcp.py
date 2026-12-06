"""Exercise the vendored arXiv MCP server through a real OpenHands agent."""

from __future__ import annotations

import json
import shutil
import sys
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


ARXIV_SOURCE = REPO_ROOT / "services/openhands/third_party/arxiv-mcp-server/upstream"
UV_BIN = shutil.which("uv")


@unittest.skipIf(Agent is None, "Requires the native OpenHands SDK environment")
@unittest.skipIf(UV_BIN is None, "Requires uv to resolve the vendored arXiv server")
class OpenHandsArxivMCPIntegrationTests(unittest.TestCase):
    def test_agent_discovers_and_calls_a_vendored_arxiv_tool(self):
        self.assertTrue((ARXIV_SOURCE / "pyproject.toml").is_file())
        self.assertTrue((ARXIV_SOURCE / "uv.lock").is_file())

        llm = LLM(
            model="openai/local-model",
            api_key="local-test-key",
            max_input_tokens=32768,
            max_output_tokens=2048,
        )
        with tempfile.TemporaryDirectory(prefix="openhands-arxiv-mcp-") as workspace:
            workspace_path = Path(workspace)
            server = MCPServer(
                transport="stdio",
                command=UV_BIN,
                args=[
                    "run",
                    "--project",
                    str(ARXIV_SOURCE),
                    "--locked",
                    "arxiv-mcp-server",
                    "--storage-path",
                    str(workspace_path / "papers"),
                ],
                env={
                    "UV_PROJECT_ENVIRONMENT": str(workspace_path / "server-env"),
                    "UV_PYTHON": sys.executable,
                },
                timeout=180,
            )
            selected = select_mcp_servers(
                {"arxiv": server},
                "Search arxiv papers about agents",
                ["literature-review"],
            )
            self.assertIn("arxiv", selected)

            conversation = Conversation(
                Agent(llm=llm, tools=[], mcp_config=selected),
                workspace=workspace,
                visualizer=None,
                max_iteration_per_run=1,
            )
            try:
                conversation.send_message(
                    "Initialize the arXiv MCP tools; do not call an LLM."
                )
                for tool_name in ("search_papers", "list_papers", "read_paper_section"):
                    self.assertIn(tool_name, conversation.agent.tools_map)

                observation = conversation.execute_tool(
                    "list_papers", MCPToolAction(data={"compact": True})
                )
                self.assertFalse(observation.is_error, str(observation))
                text = next(
                    block.text
                    for block in observation.content
                    if getattr(block, "text", "").lstrip().startswith("{")
                )
                self.assertEqual(
                    json.loads(text),
                    {"total_papers": 0, "papers": []},
                )
            finally:
                conversation.close()


if __name__ == "__main__":
    unittest.main()
