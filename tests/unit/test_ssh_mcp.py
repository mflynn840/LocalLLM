"""Tests for SSH MCP argument validation and Unix socket serialization."""

from __future__ import annotations

import json
import runpy
import sys
import types
import unittest
from unittest.mock import patch

from tests.support import load_repo_module


class StubMCPServer:
    def __init__(self, *_args, **_kwargs):
        pass

    def tool(self):
        return lambda function: function

    def run(self, **_kwargs):
        return None


import mcp.server

mcpserver_module = types.ModuleType("mcp.server.mcpserver")
mcpserver_module.MCPServer = StubMCPServer
previous_mcpserver = sys.modules.get("mcp.server.mcpserver")
previous_mcpserver_attribute = getattr(mcp.server, "mcpserver", None)
sys.modules["mcp.server.mcpserver"] = mcpserver_module
mcp.server.mcpserver = mcpserver_module
try:
    ssh = load_repo_module("ssh_mcp_tests", "services", "openhands", "ssh-mcp.py")
finally:
    if previous_mcpserver is None:
        sys.modules.pop("mcp.server.mcpserver", None)
    else:
        sys.modules["mcp.server.mcpserver"] = previous_mcpserver
    if previous_mcpserver_attribute is None:
        del mcp.server.mcpserver
    else:
        mcp.server.mcpserver = previous_mcpserver_attribute


class FakeSocket:
    def __init__(self, chunks=(b'{"exit_code":0}\n',)):
        self.chunks = list(chunks)
        self.sent = []
        self.timeout = None
        self.path = None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def settimeout(self, timeout):
        self.timeout = timeout

    def connect(self, path):
        self.path = path

    def sendall(self, payload):
        self.sent.append(payload)

    def recv(self, _size):
        return self.chunks.pop(0) if self.chunks else b""


class SSHMCPTests(unittest.TestCase):
    def test_module_entrypoint_starts_stdio_server(self):
        path = ssh.__file__
        previous_module = sys.modules.get("mcp.server.mcpserver")
        previous_attribute = getattr(mcp.server, "mcpserver", None)
        sys.modules["mcp.server.mcpserver"] = mcpserver_module
        mcp.server.mcpserver = mcpserver_module
        try:
            with patch.object(StubMCPServer, "run") as run:
                runpy.run_path(path, run_name="__main__")
            run.assert_called_once_with(transport="stdio")
        finally:
            if previous_module is None:
                sys.modules.pop("mcp.server.mcpserver", None)
            else:
                sys.modules["mcp.server.mcpserver"] = previous_module
            if previous_attribute is None:
                del mcp.server.mcpserver
            else:
                mcp.server.mcpserver = previous_attribute

    def test_host_request_sends_json_reads_one_response_and_validates_payload(self):
        connection = FakeSocket((b'{"exit_code":0}\nignored',))
        with patch.object(ssh.socket, "socket", return_value=connection):
            self.assertEqual(ssh.host_request({"operation": "ssh_hosts"}), {"exit_code": 0})
        self.assertEqual(connection.path, ssh.SOCKET_PATH)
        self.assertEqual(connection.timeout, 24 * 60 * 60)
        self.assertEqual(json.loads(connection.sent[0]), {"operation": "ssh_hosts"})

        connection = FakeSocket(())
        with patch.object(ssh.socket, "socket", return_value=connection), \
             self.assertRaisesRegex(RuntimeError, "empty or oversized"):
            ssh.host_request({})
        connection = FakeSocket((b"oversized",))
        with patch.object(ssh, "MAX_RESPONSE_BYTES", 4), \
             patch.object(ssh.socket, "socket", return_value=connection), \
             self.assertRaisesRegex(RuntimeError, "empty or oversized"):
            ssh.host_request({})
        connection = FakeSocket((b"not-json\n",))
        with patch.object(ssh.socket, "socket", return_value=connection), self.assertRaises(json.JSONDecodeError):
            ssh.host_request({})

    def test_ssh_hosts_forwards_the_list_operation(self):
        with patch.object(ssh, "host_request", return_value={"hosts": []}) as request:
            self.assertEqual(ssh.ssh_hosts(), {"hosts": []})
        request.assert_called_once_with({"operation": "ssh_hosts"})

    def test_save_and_remove_host_validate_metadata_and_forward_fields(self):
        self.assertEqual(ssh.ssh_save_host(" ", "host")["exit_code"], 2)
        self.assertEqual(ssh.ssh_save_host("k" * 65, "host")["exit_code"], 2)
        self.assertEqual(ssh.ssh_save_host("key", "host", metadata="[]")["exit_code"], 2)
        self.assertEqual(ssh.ssh_save_host("key", "host", metadata="not-json")["exit_code"], 2)
        connection = FakeSocket()
        with patch.object(ssh, "host_request", return_value={"exit_code": 0}) as request:
            result = ssh.ssh_save_host("lab", "user@host", 2222, "lab pc", '{"site":"west"}')
            removed = ssh.ssh_remove_host("lab")
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(removed["exit_code"], 0)
        self.assertEqual(request.call_args_list[0].args[0]["metadata"], {"site": "west"})
        self.assertEqual(request.call_args_list[1].args[0], {"operation": "ssh_remove_host", "key": "lab"})

    def test_exec_map_search_and_read_validate_limits(self):
        self.assertEqual(ssh.ssh_exec("lab", " ")["exit_code"], 2)
        self.assertEqual(ssh.ssh_exec("lab", "echo", 0)["exit_code"], 2)
        self.assertEqual(ssh.ssh_exec("lab", "echo", 86401)["exit_code"], 2)
        self.assertEqual(ssh.ssh_search_files("lab", "/repo", " ")["exit_code"], 2)
        self.assertEqual(ssh.ssh_search_files("lab", "/repo", "q" * 513)["exit_code"], 2)
        self.assertEqual(ssh.ssh_search_files("lab", "/repo", "q", "other")["exit_code"], 2)
        self.assertEqual(ssh.ssh_read_file("lab", "/file", offset=-1)["exit_code"], 2)
        self.assertEqual(ssh.ssh_read_file("lab", "/file", max_bytes=48001)["exit_code"], 2)

        with patch.object(ssh, "host_request", return_value={"exit_code": 0}) as request:
            ssh.ssh_exec("lab", "echo ok")
            ssh.ssh_map_files("lab", "/repo", refresh=False, offset=4, page_size=10)
            ssh.ssh_search_files("lab", "/repo", "target", "filename", "*.py")
            ssh.ssh_read_file("lab", "/file", offset=2, max_bytes=10)
        self.assertEqual(request.call_count, 4)
        self.assertEqual(request.call_args_list[2].args[0]["glob"], "*.py")

    def test_write_file_rejects_oversized_chunks_and_forwards_valid_options(self):
        class LargeEncodedText(str):
            def encode(self, *_args, **_kwargs):
                return type("LargeSize", (), {"__len__": lambda _self: 32 * 1024 * 1024 + 1})()

        self.assertEqual(ssh.ssh_write_file("lab", "/file", LargeEncodedText("x"))["exit_code"], 2)
        with patch.object(ssh, "host_request", return_value={"exit_code": 0}) as request:
            result = ssh.ssh_write_file("lab", "/file", "text", mode="0600", append=True)
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(request.call_args.args[0]["mode"], "0600")
        self.assertTrue(request.call_args.args[0]["append"])


if __name__ == "__main__":
    unittest.main()
