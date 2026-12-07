"""Exercise per-conversation MCP server cleanup and reconnect behavior.

Run inside the OpenHands container with OPENHANDS_LIVE_AGENT_TESTS=1. This is
an SDK/MCP lifecycle check and does not call the language model.
"""

from __future__ import annotations

import os
import sys
import unittest
from types import SimpleNamespace


SERVER_SOURCE = """from mcp.server.mcpserver import MCPServer
mcp = MCPServer('lifecycle-probe')
@mcp.tool()
def ping() -> str:
    return 'pong'
mcp.run(transport='stdio')
"""


class OpenHandsMcpLifecycleTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("OPENHANDS_LIVE_AGENT_TESTS") != "1":
            raise unittest.SkipTest(
                "Set OPENHANDS_LIVE_AGENT_TESTS=1 inside the OpenHands container"
            )
        from openhands.sdk.mcp import create_mcp_tools
        from openhands.sdk.mcp.config import MCPServer
        from openhands.agent_server.mcp_lifecycle import (
            close_conversation_mcp_clients,
            suspend_conversation_mcp_transports,
        )

        cls.create_mcp_tools = staticmethod(create_mcp_tools)
        cls.MCPServer = MCPServer
        cls.close_conversation_mcp_clients = staticmethod(
            close_conversation_mcp_clients
        )
        cls.suspend_conversation_mcp_transports = staticmethod(
            suspend_conversation_mcp_transports
        )

    def make_client(self):
        config = self.MCPServer(
            transport="stdio",
            command=sys.executable,
            args=["-u", "-c", SERVER_SOURCE],
            timeout=10,
        )
        return self.create_mcp_tools({"lifecycle-probe": config}, timeout=10)

    @staticmethod
    def as_conversation(client, conversation_id):
        tools = {tool.name: tool for tool in client.tools}
        return SimpleNamespace(
            id=conversation_id,
            agent=SimpleNamespace(tools_map=tools),
        )

    async def test_paused_agent_releases_its_server_and_reconnects_independently(self):
        first = None
        second = None
        try:
            first = self.make_client()
            second = self.make_client()
            first_pids = first._get_transport_subprocess_pids()
            second_pids = second._get_transport_subprocess_pids()
            self.assertEqual(len(first_pids), 1)
            self.assertEqual(len(second_pids), 1)
            self.assertNotEqual(first_pids, second_pids)

            for _ in range(3):
                suspended = await self.suspend_conversation_mcp_transports(
                    self.as_conversation(first, "first-agent")
                )
                self.assertEqual(suspended, 1)
                self.assertFalse(first.is_connected())
                self.assertEqual(first._get_transport_subprocess_pids(), [])
                self.assertTrue(second.is_connected())
                self.assertEqual(second._get_transport_subprocess_pids(), second_pids)

                first.call_async_from_sync(first.connect, timeout=10)
                first_pids = first._get_transport_subprocess_pids()
                self.assertTrue(first.is_connected())
                self.assertEqual(len(first_pids), 1)
                self.assertTrue(second.is_connected())
                self.assertEqual(second._get_transport_subprocess_pids(), second_pids)

            closed = await self.close_conversation_mcp_clients(
                self.as_conversation(first, "first-agent")
            )
            self.assertEqual(closed, 1)
            self.assertEqual(first._get_transport_subprocess_pids(), [])
            self.assertTrue(second.is_connected())
            self.assertEqual(second._get_transport_subprocess_pids(), second_pids)
        finally:
            if first is not None:
                first.sync_close()
            if second is not None:
                second.sync_close()


if __name__ == "__main__":
    unittest.main()
