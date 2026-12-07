import asyncio
from types import SimpleNamespace
import unittest

from tests.support import load_repo_module

mcp_lifecycle = load_repo_module(
    "mcp_lifecycle", "services", "openhands", "mcp_lifecycle.py"
)


class FakeClient:
    def __init__(self):
        self.connected = True
        self._closed = False
        self.close_count = 0
        self.sync_close_count = 0

    def is_connected(self):
        return self.connected

    def call_async_from_sync(self, awaitable_or_fn, *, timeout):
        return asyncio.run(awaitable_or_fn())

    async def close(self):
        self.close_count += 1
        self.connected = False

    def sync_close(self):
        self.sync_close_count += 1
        self.connected = False
        self._closed = True


class FakeTool:
    def __init__(self, client):
        self._executor = SimpleNamespace(client=client)

    def as_executable(self):
        return SimpleNamespace(executor=self._executor)


class ConversationScopedMcpLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_suspends_each_conversation_own_clients_only_once(self):
        first_client = FakeClient()
        second_client = FakeClient()
        first = SimpleNamespace(
            id="first",
            agent=SimpleNamespace(
                tools_map={
                    "first_a": FakeTool(first_client),
                    "first_b": FakeTool(first_client),
                }
            ),
        )
        second = SimpleNamespace(
            id="second",
            agent=SimpleNamespace(tools_map={"second": FakeTool(second_client)}),
        )

        self.assertEqual(
            await mcp_lifecycle.suspend_conversation_mcp_transports(first), 1
        )
        self.assertEqual(first_client.close_count, 1)
        self.assertTrue(second_client.is_connected())
        self.assertEqual(second_client.close_count, 0)

        self.assertEqual(
            await mcp_lifecycle.suspend_conversation_mcp_transports(second), 1
        )
        self.assertEqual(second_client.close_count, 1)

    async def test_skips_clients_that_are_already_disconnected(self):
        client = FakeClient()
        client.connected = False
        conversation = SimpleNamespace(
            id="idle",
            agent=SimpleNamespace(tools_map={"tool": FakeTool(client)}),
        )
        self.assertEqual(
            await mcp_lifecycle.suspend_conversation_mcp_transports(conversation), 0
        )
        self.assertEqual(client.close_count, 0)

    async def test_teardown_closes_only_the_conversation_owned_client(self):
        first_client = FakeClient()
        second_client = FakeClient()
        first = SimpleNamespace(
            id="first",
            agent=SimpleNamespace(
                tools_map={
                    "first_a": FakeTool(first_client),
                    "first_b": FakeTool(first_client),
                }
            ),
        )
        second = SimpleNamespace(
            id="second",
            agent=SimpleNamespace(tools_map={"second": FakeTool(second_client)}),
        )

        self.assertEqual(
            await mcp_lifecycle.close_conversation_mcp_clients(first), 1
        )
        self.assertEqual(first_client.sync_close_count, 1)
        self.assertFalse(first_client.is_connected())
        self.assertTrue(second_client.is_connected())
        self.assertEqual(second_client.sync_close_count, 0)


if __name__ == "__main__":
    unittest.main()
