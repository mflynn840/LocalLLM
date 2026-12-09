"""Exercise every registered MCP route through the real OpenHands SDK agent."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.support import REPO_ROOT, load_repo_module

try:
    from openhands.sdk import Agent, Conversation, LLM
    from openhands.sdk.mcp import MCPServer
    from openhands.sdk.mcp.definition import MCPToolAction
except ImportError:
    Agent = Conversation = LLM = MCPServer = MCPToolAction = None

sys.path.insert(0, str(REPO_ROOT / "services/openhands"))
from skill_selection import select_mcp_servers


PROBE_SERVER = REPO_ROOT / "tests/fixtures/mcp_agent_probe_server.py"
CONFIGURE_MCP = load_repo_module(
    "agent_mcp_registry_configure",
    "scripts", "openhands", "configure-openhands-mcp.py",
)

# IDs registered by configure-openhands-mcp.py, runtime/mcp-packages.json, or
# config/openhands-mcp-stack.json.
MCP_ROUTES = (
    ("local-memory", "Remember this project decision", (), {}),
    ("local-web-search", "Search online for the latest release", (), {}),
    ("local-file-edit", "Edit this file", (), {}),
    ("local-filesystem", "List the files in this directory", (), {}),
    ("sequential-thinking", "Think through a complex design step by step", (), {}),
    ("local-repo-context", "Find evidence in this repository", (), {}),
    ("context7", "Find current package documentation for Python", (), {}),
    ("local-blender", "Inspect this Blender scene", (), {}),
    ("local-3mf-maker", "Export this mesh as a 3MF for OrcaSlicer", (), {}),
    ("local-orcaslicer", "Inspect the OrcaSlicer printer profile", (), {}),
    ("lazy-tools", "Find available MCP tools in the catalog", (), {}),
    ("unity-mcp", "Create a GameObject in the Unity Editor", (), {}),
    ("unity-mcp-resources", "Create a GameObject in the Unity Editor", (), {}),
    ("ssh-hosts", "SSH into the Jetson host", (), {}),
    ("serena", "Find callers and references for this symbol", (), {}),
    ("arxiv", "Search arxiv papers about agents", (), {}),
    ("paperswithcode", "Search Papers With Code papers about agents", (), {}),
    ("mlflow", "Inspect MLflow experiments", (), {}),
    ("postgres", "Query the PostgreSQL schema", (), {}),
    ("github", "Inspect GitHub workflows", (), {}),
    ("sentry", "Inspect Sentry errors", (), {}),
    ("npm-playwright-mcp", "Take a browser screenshot", (), {}),
    ("npm-browsermcp-mcp", "Connect to the browser extension", (), {}),
    ("npm-wonderwhy-er-desktop-commander", "Use Desktop Commander", (), {}),
)


@unittest.skipIf(Agent is None, "Requires the native OpenHands SDK environment")
class OpenHandsAgentMCPRegistryTests(unittest.TestCase):
    def test_agent_probe_inventory_matches_startup_registration(self):
        registered = set()
        capture = lambda server_id, *_args, **_kwargs: registered.add(server_id)
        installed = [
            {"id": "npm-browsermcp-mcp", "server": {"transport": "stdio"}},
            {"id": "npm-wonderwhy-er-desktop-commander", "server": {"transport": "stdio"}},
        ]
        with tempfile.TemporaryDirectory(prefix="openhands-mcp-config-") as tmp:
            tool_dir = Path(tmp)
            (tool_dir / "serena").touch()
            with patch.object(CONFIGURE_MCP, "load_installed_servers", return_value=installed), \
                 patch.object(CONFIGURE_MCP, "PYTHON_BIN_DIR", tool_dir), \
                 patch.object(CONFIGURE_MCP, "LAZY_TOOL_BIN", tool_dir / "missing-lazy-tool"), \
                 patch.object(CONFIGURE_MCP, "LAZY_TOOL_CONFIG", tool_dir / "missing-lazy-tool.yaml"), \
                 patch.object(CONFIGURE_MCP, "ensure_serena_python_project"), \
                 patch.object(CONFIGURE_MCP, "save_server", side_effect=capture), \
                 patch.object(CONFIGURE_MCP, "save_optional_server", side_effect=capture), \
                 patch.object(CONFIGURE_MCP, "persist_server", side_effect=capture), \
                 patch.object(CONFIGURE_MCP, "set_enabled"), \
                 patch.dict(os.environ, {
                     "OPENHANDS_WEB_SEARCH_MCP_ENABLED": "true",
                 "OPENHANDS_MEMORY_MCP_API_KEY": "test-memory-key",
                     "OPENHANDS_POSTGRES_URI": "",
                     "OPENHANDS_GITHUB_TOKEN": "",
                     "OPENHANDS_SENTRY_TOKEN": "",
                 }):
                CONFIGURE_MCP.configure()

        expected = {server_id for server_id, _, _, _ in MCP_ROUTES}
        self.assertEqual(registered, expected)

    def test_every_registered_mcp_is_routed_visible_and_callable(self):
        # Verify the production task selector routes each integration from the
        # same kind of request that should make it available to an agent.
        declared = {
            server_id: MCPServer(
                transport="stdio",
                command=sys.executable,
                args=[str(PROBE_SERVER)],
                env={"MCP_PROBE_SERVER_ID": server_id},
                timeout=60,
            )
            for server_id, _, _, _ in MCP_ROUTES
        }
        for server_id, query, skills, tags in MCP_ROUTES:
            with self.subTest(route=server_id):
                selected = select_mcp_servers(declared, query, skills, tags)
                self.assertIn(server_id, selected, f"Task selector omitted {server_id}")

        # No model inference is needed here: the conversation discovers the
        # MCP schemas, then dispatches typed tool actions through OpenHands.
        llm = LLM(
            model="openai/local-model",
            api_key="local-test-key",
            max_input_tokens=32768,
            max_output_tokens=2048,
        )
        for index, (server_id, _, _, _) in enumerate(MCP_ROUTES):
            with self.subTest(server=server_id), tempfile.TemporaryDirectory(
                prefix="openhands-agent-mcp-"
            ) as workspace:
                _, query, skills, tags = MCP_ROUTES[index]
                mcp_config = select_mcp_servers(declared, query, skills, tags)
                conversation = Conversation(
                    Agent(llm=llm, tools=[], mcp_config=mcp_config),
                    workspace=workspace,
                    visualizer=None,
                    max_iteration_per_run=1,
                )
                try:
                    conversation.send_message("Initialize MCP tools; do not call an LLM.")
                    tool_name = f"{server_id}_agent_mcp_probe"
                    self.assertIn(tool_name, conversation.agent.tools_map)
                    nonce = f"probe-{index}"
                    observation = conversation.execute_tool(
                        tool_name,
                        MCPToolAction(data={"server_id": server_id, "nonce": nonce}),
                    )
                    self.assertFalse(observation.is_error, str(observation))
                    receipt_text = next(
                        block.text for block in observation.content
                        if getattr(block, "text", "").lstrip().startswith("{")
                    )
                    receipt = json.loads(receipt_text)
                    self.assertEqual(receipt, {
                        "server_id": server_id,
                        "nonce": nonce,
                        "status": "called",
                    })
                finally:
                    conversation.close()


if __name__ == "__main__":
    unittest.main()
