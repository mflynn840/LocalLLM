"""Exercise the vendored upstream memory server through an OpenHands agent."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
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


UPSTREAM = REPO_ROOT / "services/openhands/third_party/mcp-memory-service/upstream"


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def wait_for_server(process: subprocess.Popen, port: int, log_file, timeout: float = 240) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            log_file.flush()
            log_file.seek(0)
            raise AssertionError(
                "Vendored MCP Memory Service exited during startup:\n"
                + log_file.read().decode("utf-8", errors="replace")
            )
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.1)
    raise AssertionError("Vendored MCP Memory Service did not start before the timeout")


def observation_json(observation) -> dict:
    structured = getattr(observation, "structured_content", None)
    if isinstance(structured, dict):
        return structured
    for block in getattr(observation, "content", ()):
        text = getattr(block, "text", "")
        try:
            value = json.loads(text)
        except (TypeError, json.JSONDecodeError):
            continue
        if isinstance(value, dict):
            return value
    raise AssertionError(f"MCP tool did not return a JSON object: {observation!r}")


@unittest.skipIf(Agent is None, "Requires the native OpenHands SDK environment")
class OpenHandsMemoryServiceIntegrationTests(unittest.TestCase):
    def test_agent_discovers_and_uses_vendored_memory_tools(self):
        uv = shutil.which("uv")
        self.assertIsNotNone(uv, "Install uv to run the isolated upstream memory service")

        with tempfile.TemporaryDirectory(prefix="openhands-memory-mcp-") as temporary:
            root = Path(temporary)
            port = free_port()
            env = os.environ.copy()
            env.update(
                {
                    "UV_PROJECT_ENVIRONMENT": str(root / "venv"),
                    "MCP_ALLOW_ANONYMOUS_ACCESS": "true",
                    "MCP_MDNS_ENABLED": "false",
                    "MCP_MEMORY_ALLOW_HASH_EMBEDDINGS": "true",
                    "MCP_MEMORY_BASE_DIR": str(root / "data"),
                    "MCP_MEMORY_SQLITE_PATH": str(root / "data" / "memory.db"),
                    "MCP_MEMORY_STORAGE_BACKEND": "sqlite_vec",
                    "MCP_MEMORY_USE_ONNX": "false",
                    "MCP_STREAMABLE_HTTP_MODE": "1",
                    "MCP_SSE_HOST": "127.0.0.1",
                    "MCP_SSE_PORT": str(port),
                }
            )
            command = [
                uv,
                "run",
                "--project",
                str(UPSTREAM),
                "--locked",
                "--no-dev",
                "memory",
                "server",
                "--streamable-http",
                "--sse-host",
                "127.0.0.1",
                "--sse-port",
                str(port),
            ]

            with (root / "upstream.log").open("w+b") as log_file:
                process = subprocess.Popen(command, env=env, stdout=log_file, stderr=log_file)
                conversation = None
                memory_hash = None
                try:
                    wait_for_server(process, port, log_file)
                    server = MCPServer(
                        transport="streamable-http",
                        url=f"http://127.0.0.1:{port}/mcp",
                        timeout=60,
                    )
                    selected = select_mcp_servers(
                        {"local-memory": server}, "Remember this project decision", [], {}
                    )
                    self.assertIn("local-memory", selected)

                    llm = LLM(
                        model="openai/local-model",
                        api_key="local-test-key",
                        max_input_tokens=32768,
                        max_output_tokens=2048,
                    )
                    conversation = Conversation(
                        Agent(llm=llm, tools=[], mcp_config=selected),
                        workspace=str(root),
                        visualizer=None,
                        max_iteration_per_run=1,
                    )
                    conversation.send_message("Initialize MCP tools; do not call an LLM.")

                    tool_names = set(conversation.agent.tools_map)
                    store_tool = next((name for name in tool_names if name.endswith("_store_memory")), None)
                    tag_search_tool = next((name for name in tool_names if name.endswith("_search_by_tag")), None)
                    delete_tool = next((name for name in tool_names if name.endswith("_delete_memory")), None)
                    self.assertTrue(store_tool, f"Agent did not discover store_memory: {sorted(tool_names)}")
                    self.assertTrue(tag_search_tool, f"Agent did not discover search_by_tag: {sorted(tool_names)}")
                    self.assertTrue(delete_tool, f"Agent did not discover delete_memory: {sorted(tool_names)}")

                    tag = "openhands-integration-" + root.name
                    content = f"{root.name}: OpenHands can persist and retrieve upstream MCP memory"
                    stored = conversation.execute_tool(
                        store_tool,
                        MCPToolAction(data={"content": content, "tags": [tag], "memory_type": "note"}),
                    )
                    self.assertFalse(stored.is_error, str(stored))
                    stored_value = observation_json(stored)
                    self.assertTrue(stored_value["success"], stored_value)
                    memory_hash = stored_value["content_hash"]

                    found = conversation.execute_tool(
                        tag_search_tool,
                        MCPToolAction(data={"tags": [tag]}),
                    )
                    self.assertFalse(found.is_error, str(found))
                    memories = observation_json(found)["memories"]
                    self.assertTrue(
                        any(item["content_hash"] == memory_hash and item["content"] == content for item in memories),
                        memories,
                    )

                    deleted = conversation.execute_tool(
                        delete_tool,
                        MCPToolAction(data={"content_hash": memory_hash}),
                    )
                    self.assertFalse(deleted.is_error, str(deleted))
                    self.assertTrue(observation_json(deleted)["success"])
                    memory_hash = None
                finally:
                    if conversation is not None:
                        if memory_hash:
                            name = next(
                                (item for item in conversation.agent.tools_map if item.endswith("_delete_memory")),
                                None,
                            )
                            if name:
                                conversation.execute_tool(
                                    name,
                                    MCPToolAction(data={"content_hash": memory_hash}),
                                )
                        conversation.close()
                    if process.poll() is None:
                        process.terminate()
                        try:
                            process.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait(timeout=10)


if __name__ == "__main__":
    unittest.main()
