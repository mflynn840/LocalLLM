"""Verify the OpenHands agent discovers and invokes the vendored MCP tool."""

from __future__ import annotations

import json
import os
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


SERVER_ENTRY = Path(
    os.environ.get(
        "OPENHANDS_SEQUENTIAL_THINKING_MCP_ENTRY",
        "/opt/agent-canvas/sequential-thinking-mcp/dist/index.js",
    )
)
if not SERVER_ENTRY.is_file():
    SERVER_ENTRY = (
        REPO_ROOT
        / "services/openhands/third_party/sequential-thinking/upstream/dist/index.js"
    )


@unittest.skipIf(Agent is None, "Requires the native OpenHands SDK environment")
class OpenHandsSequentialThinkingMCPIntegrationTests(unittest.TestCase):
    def test_agent_discovers_and_calls_the_vendored_sequential_thinking_tool(self):
        if not SERVER_ENTRY.is_file():
            self.skipTest("Build the vendored MCP package before running this integration test")
        node = shutil.which("node")
        if node is None:
            self.skipTest("Node.js is required to launch the vendored MCP server")

        server = MCPServer(
            transport="stdio",
            command=node,
            args=[str(SERVER_ENTRY)],
            env={"DISABLE_THOUGHT_LOGGING": "true"},
            timeout=60,
        )
        selected = select_mcp_servers(
            {"sequential-thinking": server},
            "Think through a complex design step by step",
            [],
        )
        self.assertIn("sequential-thinking", selected)

        llm = LLM(
            model="openai/local-model",
            api_key="local-test-key",
            max_input_tokens=32768,
            max_output_tokens=2048,
        )
        with tempfile.TemporaryDirectory(prefix="openhands-sequential-thinking-") as workspace:
            conversation = Conversation(
                Agent(llm=llm, tools=[], mcp_config=selected),
                workspace=workspace,
                visualizer=None,
                max_iteration_per_run=1,
            )
            try:
                conversation.send_message("Initialize MCP tools only; do not call an LLM.")
                tool_name = next(
                    (name for name in conversation.agent.tools_map
                     if name == "sequentialthinking" or name.endswith("_sequentialthinking")),
                    None,
                )
                self.assertIsNotNone(tool_name, conversation.agent.tools_map)
                observation = conversation.execute_tool(
                    tool_name,
                    MCPToolAction(data={
                        "thought": "Record the first integration-test reasoning step.",
                        "thoughtNumber": 1,
                        "totalThoughts": 1,
                        "nextThoughtNeeded": False,
                    }),
                )
                self.assertFalse(observation.is_error, str(observation))
                text = next(
                    block.text for block in observation.content
                    if getattr(block, "text", "").lstrip().startswith("{")
                )
                result = json.loads(text)
                self.assertEqual(result["thoughtNumber"], 1)
                self.assertEqual(result["thoughtHistoryLength"], 1)
                self.assertFalse(result["nextThoughtNeeded"])
            finally:
                conversation.close()


if __name__ == "__main__":
    unittest.main()
