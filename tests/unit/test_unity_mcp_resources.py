import asyncio
import json
import sys
import types
import unittest
from unittest.mock import patch

from tests.support import load_repo_module


class FakeMCPServer:
    def __init__(self, _name):
        pass

    def tool(self):
        return lambda function: function


def load_adapter():
    mcp = types.ModuleType("mcp")
    mcp.ClientSession = object
    client = types.ModuleType("mcp.client")
    streamable_http = types.ModuleType("mcp.client.streamable_http")
    streamable_http.streamable_http_client = lambda *_args, **_kwargs: None
    server = types.ModuleType("mcp.server")
    mcpserver = types.ModuleType("mcp.server.mcpserver")
    mcpserver.MCPServer = FakeMCPServer
    modules = {
        "mcp": mcp,
        "mcp.client": client,
        "mcp.client.streamable_http": streamable_http,
        "mcp.server": server,
        "mcp.server.mcpserver": mcpserver,
    }
    with patch.dict(sys.modules, modules):
        return load_repo_module(
            "unity_mcp_resources_under_test",
            "services", "openhands", "unity_mcp_resources.py",
        )


adapter = load_adapter()


class FakeToolResult:
    def __init__(self, payload, *, is_error=False):
        self.content = [types.SimpleNamespace(text=json.dumps(payload))]
        self.isError = is_error


class UnityMCPAdapterTests(unittest.TestCase):
    def test_filtered_playmode_test_is_started_and_polled_once(self):
        class Session:
            def __init__(self):
                self.calls = []

            async def call_tool(self, name, arguments):
                self.calls.append((name, arguments))
                if name == "run_tests":
                    return FakeToolResult({"success": True, "data": {"job_id": "job-1"}})
                return FakeToolResult({
                    "success": True,
                    "data": {
                        "status": "failed",
                        "result": {
                            "summary": {"total": 2, "passed": 1, "failed": 1},
                            "results": [{
                                "fullName": "GameplayTests.PlayerCanInteract",
                                "state": "Failed",
                                "message": "Interaction was not registered",
                            }],
                        },
                    },
                })

        session = Session()

        async def invoke(callback):
            return await callback(session)

        with patch.object(adapter, "_with_unity_session", side_effect=invoke):
            result = asyncio.run(adapter.run_unity_tests(
                mode="PlayMode",
                test_names=["GameplayTests.PlayerCanInteract"],
                wait_timeout_seconds=30,
            ))

        self.assertEqual([name for name, _ in session.calls], ["run_tests", "get_test_job"])
        self.assertEqual(session.calls[0][1]["mode"], "PlayMode")
        self.assertEqual(session.calls[0][1]["test_names"], ["GameplayTests.PlayerCanInteract"])
        self.assertEqual(session.calls[1][1], {
            "job_id": "job-1", "include_failed_tests": True, "wait_timeout": 30,
        })
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["summary"], {"total": 2, "passed": 1, "failed": 1})
        self.assertEqual(result["failures"][0]["name"], "GameplayTests.PlayerCanInteract")

    def test_test_run_requires_a_filter_or_explicit_full_suite(self):
        with patch.object(adapter, "_with_unity_session") as connect:
            result = asyncio.run(adapter.run_unity_tests())
        self.assertFalse(result["success"])
        self.assertIn("run_all=true", result["error"])
        connect.assert_not_called()

    def test_running_job_is_returned_without_restarting_it(self):
        class Session:
            def __init__(self):
                self.calls = []

            async def call_tool(self, name, arguments):
                self.calls.append(name)
                payload = {"success": True, "data": {"job_id": "job-2"}}
                if name == "get_test_job":
                    payload["data"] = {"job_id": "job-2", "status": "running"}
                return FakeToolResult(payload)

        session = Session()

        async def invoke(callback):
            return await callback(session)

        with patch.object(adapter, "_with_unity_session", side_effect=invoke):
            result = asyncio.run(adapter.run_unity_tests(
                mode="EditMode", run_all=True, wait_timeout_seconds=5,
            ))

        self.assertEqual(session.calls, ["run_tests", "get_test_job"])
        self.assertEqual(result["status"], "running")
        self.assertIn("Do not start it again", result["next_step"])

    def test_test_wait_is_capped_to_one_minute(self):
        result = asyncio.run(adapter.run_unity_tests(
            mode="EditMode", run_all=True, wait_timeout_seconds=61,
        ))
        self.assertFalse(result["success"])
        self.assertIn("between 5 and 60", result["error"])

    def test_capability_inventory_reports_unity_test_framework_and_editor_tools(self):
        class Session:
            async def list_tools(self):
                tools = [
                    types.SimpleNamespace(name="run_tests", description="Run a filtered suite."),
                    types.SimpleNamespace(name="get_test_job", description="Wait for a test job."),
                    types.SimpleNamespace(name="manage_editor", description="Control Play Mode."),
                    types.SimpleNamespace(name="manage_camera", description="Capture Game View."),
                    types.SimpleNamespace(name="read_console", description="Read editor logs."),
                ]
                return types.SimpleNamespace(tools=tools)

            async def list_resources(self):
                return types.SimpleNamespace(resources=[
                    types.SimpleNamespace(uri="mcpforunity://editor/state"),
                    types.SimpleNamespace(uri="mcpforunity://tests"),
                ])

        async def invoke(callback):
            return await callback(Session())

        with patch.object(adapter, "_with_unity_session", side_effect=invoke):
            result = asyncio.run(adapter.inspect_unity_test_capabilities())

        self.assertTrue(result["unity_mcp_reachable"])
        self.assertTrue(result["unity_test_framework"]["available"])
        self.assertTrue(result["editor_playmode_controls"])
        self.assertTrue(result["game_view_screenshots"])
        self.assertFalse(result["runtime_input_tools"])
        self.assertIn("mcpforunity://tests", result["resources"])


if __name__ == "__main__":
    unittest.main()
