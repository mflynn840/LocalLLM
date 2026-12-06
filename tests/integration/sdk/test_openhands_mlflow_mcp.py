"""Exercise the vendored MLflow MCP through OpenHands' SDK agent client."""

from __future__ import annotations

import json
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


MLFLOW_MCP_SOURCE = REPO_ROOT / "services/openhands/third_party/mlflow-mcp/upstream/src"
PROBE_SERVER = REPO_ROOT / "tests/fixtures/mlflow_mcp_openhands_server.py"


@unittest.skipIf(Agent is None, "Requires the native OpenHands SDK environment")
class OpenHandsMlflowMCPIntegrationTests(unittest.TestCase):
    def test_agent_discovers_and_calls_a_vendored_mlflow_tool(self):
        server = MCPServer(
            transport="stdio",
            command=sys.executable,
            args=[str(PROBE_SERVER)],
            env={
                "OPENHANDS_MLFLOW_MCP_SOURCE": str(MLFLOW_MCP_SOURCE),
                "MLFLOW_TRACKING_URI": "sqlite:////tmp/openhands-mlflow-mcp-test.db",
            },
            timeout=60,
        )
        selected = select_mcp_servers(
            {"mlflow": server}, "Inspect MLflow experiments", []
        )
        self.assertIn("mlflow", selected)

        llm = LLM(
            model="openai/local-model",
            api_key="local-test-key",
            max_input_tokens=32768,
            max_output_tokens=2048,
        )
        with tempfile.TemporaryDirectory(prefix="openhands-mlflow-mcp-") as workspace:
            conversation = Conversation(
                Agent(llm=llm, tools=[], mcp_config=selected),
                workspace=workspace,
                visualizer=None,
                max_iteration_per_run=1,
            )
            try:
                conversation.send_message("Initialize the MLflow MCP tools; do not call an LLM.")
                self.assertIn("get_experiments", conversation.agent.tools_map)
                observation = conversation.execute_tool(
                    "get_experiments", MCPToolAction(data={})
                )
                self.assertFalse(observation.is_error, str(observation))
                texts = [getattr(block, "text", "") for block in observation.content]
                payload = next(text for text in texts if text.lstrip().startswith("{"))
                self.assertEqual(json.loads(payload), {
                    "name": "openhands-integration",
                    "id": "test-experiment-42",
                })
            finally:
                conversation.close()


if __name__ == "__main__":
    unittest.main()
