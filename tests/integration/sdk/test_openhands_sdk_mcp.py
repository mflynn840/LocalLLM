"""Run with runtime/openhands-native/venv/bin/python; uses a real MCP subprocess."""
import sys
import unittest
from pathlib import Path
from tests.support import REPO_ROOT

try:
    from openhands.sdk.mcp import MCPServer, create_mcp_tools
except ImportError:
    MCPServer = create_mcp_tools = None


@unittest.skipIf(MCPServer is None, "OpenHands SDK is not installed in this Python environment")
class SDKMCPTests(unittest.TestCase):
    def test_discovery_tool_call_and_resource(self):
        server = REPO_ROOT / "tests" / "fixtures" / "mcp_server.py"
        config = {"localtest": MCPServer(transport="stdio", command=sys.executable, args=[str(server)])}
        with create_mcp_tools(config, timeout=20) as client:
            names = [tool.name for tool in client.tools]
            self.assertEqual(len(names), 1, names)
            result = client.call_async_from_sync(client.call_tool, names[0], {"left": 3, "right": 4}, timeout=10)
            self.assertIn("7", str(result))
            resources = client.call_async_from_sync(client.list_resources, timeout=10)
            self.assertTrue(any(str(item.uri).endswith("test://message") for item in resources), resources)
            resource = client.call_async_from_sync(client.read_resource, str(resources[0].uri), timeout=10)
            self.assertIn("local MCP resource", str(resource))


if __name__ == "__main__":
    unittest.main()
