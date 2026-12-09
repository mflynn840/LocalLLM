"""Protocol tests for the host terminal's Unix socket handler."""

from __future__ import annotations

import json
import errno
import runpy
import tty
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.support import REPO_ROOT, load_repo_module


bridge = load_repo_module("host_terminal_protocol", "services", "openhands", "host-terminal.py")
SCRIPT = REPO_ROOT / "services/openhands/host-terminal.py"


class FakeConnection:
    def __init__(self, *chunks: bytes):
        self.chunks = list(chunks)
        self.sent = []
        self.closed = False

    def recv(self, _size: int) -> bytes:
        return self.chunks.pop(0) if self.chunks else b""

    def sendall(self, data: bytes) -> None:
        self.sent.append(data)

    def close(self) -> None:
        self.closed = True


class HostTerminalProtocolTests(unittest.TestCase):
    def test_terminal_client_filters_split_bracketed_paste_mode_controls(self):
        control_filter = bridge.BracketedPasteControlFilter()
        self.assertEqual(control_filter.feed(b"before\x1b[?2004"), b"before")
        self.assertEqual(control_filter.feed(b"hline\x1b[?2004lafter"), b"lineafter")
        self.assertEqual(control_filter.feed(b"\x1b[31mcolored\x1b[0m"), b"\x1b[31mcolored\x1b[0m")

    def test_header_json_and_workspace_validation_errors_close_connection(self):
        cases = (
            (FakeConnection(), {}, "request too large or missing newline"),
            (FakeConnection(b"not-json\n"), {}, "invalid terminal request"),
            (FakeConnection(b"[]\n"), {}, "request must be a JSON object"),
            (FakeConnection(b'{"cwd":7}\n'), {}, "cwd must be a path string"),
            (FakeConnection(b'{"cwd":"/path-that-does-not-exist"}\n'), {}, "working directory must exist"),
        )
        for connection, _options, message in cases:
            with self.subTest(message=message):
                bridge.handle_connection(connection, "/workspace")
                self.assertIn(message, b"".join(connection.sent).decode())
                self.assertTrue(connection.closed)

    def test_request_size_limit_and_socket_read_error_return_json_errors(self):
        oversized = FakeConnection(b"not-a-header")
        with patch.object(bridge, "MAX_REQUEST_BYTES", 4):
            bridge.handle_connection(oversized, "/workspace")
        self.assertIn(b"request too large", b"".join(oversized.sent))

        failing = FakeConnection()
        with patch.object(failing, "recv", side_effect=OSError("socket broke")):
            bridge.handle_connection(failing, "/workspace")
        self.assertIn(b"socket broke", b"".join(failing.sent))
        self.assertTrue(failing.closed)

    def test_ssh_protocol_dispatches_without_entering_a_pty(self):
        connection = FakeConnection(b'{"operation":"ssh_hosts"}\n')
        with patch.object(bridge, "ssh_send", side_effect=lambda _request, conn: conn.sendall(b'{"exit_code":0}\n')) as send:
            bridge.handle_connection(connection, "/workspace")
        send.assert_called_once()
        self.assertEqual(connection.sent, [b'{"exit_code":0}\n'])

    def test_child_setup_maps_project_paths_and_filters_prompt_environment(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            host_workspace = Path(tmp)
            requested = host_workspace / "subdir"
            requested.mkdir()
            request = {
                "cwd": "/projects/subdir",
                "host_workspace": str(host_workspace),
                "env": {"PS1": "prompt", "PS2": "x" * 513, "TERM": 4},
            }
            connection = FakeConnection((json.dumps(request) + "\nfirst\r\nsecond\r\n").encode())
            changed = []
            exec_calls = []
            with patch.object(bridge.pty, "fork", return_value=(0, 77)), \
                 patch.object(bridge.os, "chdir", side_effect=changed.append), \
                 patch.object(bridge.os, "execvpe", side_effect=lambda *args: exec_calls.append(args)), \
                 patch.object(bridge.os.environ, "copy", return_value={}), \
                 patch.object(bridge.os, "write"), \
                 patch.object(bridge.select, "select", return_value=([], [], [])), \
                 patch.object(bridge.os, "close"), \
                 patch.object(bridge.os, "waitpid", return_value=(12, 0)):
                bridge.handle_connection(connection, str(host_workspace))
            self.assertEqual(changed, [str(requested)])
            self.assertEqual(exec_calls[0][2]["PS1"], "prompt")
            self.assertNotIn("PS2", exec_calls[0][2])
            self.assertNotIn("TERM", exec_calls[0][2])

    def test_child_uses_service_workspace_for_invalid_host_workspace(self):
        connection = FakeConnection((json.dumps({
            "cwd": "/projects", "host_workspace": "/path-that-does-not-exist", "env": "invalid",
        }) + "\n").encode())
        changed = []
        with patch.object(bridge.pty, "fork", return_value=(0, 77)), \
             patch.object(bridge.os, "chdir", side_effect=changed.append), \
             patch.object(bridge.os, "execvpe"), \
             patch.object(bridge.os, "write"), \
             patch.object(bridge.select, "select", return_value=([], [], [])), \
             patch.object(bridge.os, "close"), \
             patch.object(bridge.os, "waitpid", return_value=(12, 0)):
            bridge.handle_connection(connection, str(REPO_ROOT))
        self.assertEqual(changed, [str(REPO_ROOT)])

    def test_parent_loop_relays_input_output_and_terminates_on_disconnect(self):
        workspace = str(REPO_ROOT)
        connection = FakeConnection((json.dumps({"cwd": workspace}) + "\n").encode(), b"one\r\ntwo\r\n", b"")
        select_results = [([connection], [], []), ([77], [], []), ([connection], [], [])]
        waits = [(0, None), (0, None), (23, 0)]
        with patch.object(bridge.pty, "fork", return_value=(23, 77)), \
             patch.object(bridge.fcntl, "ioctl"), \
             patch.object(bridge.select, "select", side_effect=select_results), \
             patch.object(bridge.os, "write") as write, \
             patch.object(bridge.os, "read", return_value=b"terminal output"), \
             patch.object(bridge.os, "waitpid", side_effect=waits), \
             patch.object(bridge.os, "close"):
            bridge.handle_connection(connection, workspace)
        self.assertTrue(any(call.args[1] == b"one\n" for call in write.call_args_list))
        self.assertTrue(any(call.args[1] == b"two\n" for call in write.call_args_list))
        self.assertIn(b"terminal output", connection.sent)
        self.assertTrue(connection.closed)

    def test_pty_eio_after_shell_exit_is_treated_as_normal_eof(self):
        connection = FakeConnection((json.dumps({"cwd": str(REPO_ROOT)}) + "\n").encode())
        with patch.object(bridge.pty, "fork", return_value=(23, 77)), \
             patch.object(bridge.fcntl, "ioctl"), \
             patch.object(bridge.os, "chdir"), \
             patch.object(bridge.os, "execvpe"), \
             patch.object(bridge.select, "select", return_value=([77], [], [])), \
             patch.object(bridge.os, "read", side_effect=OSError(errno.EIO, "Input/output error")), \
             patch.object(bridge.os, "waitpid", return_value=(23, 0)), \
             patch.object(bridge.os, "close"):
            bridge.handle_connection(connection, str(REPO_ROOT))
        self.assertFalse(any(b"invalid terminal request" in chunk for chunk in connection.sent))
        self.assertTrue(connection.closed)

    def test_stdin_socket_client_sends_handshake_and_closes_on_remote_eof(self):
        class ClientSocket:
            def __init__(self):
                self.sent = []
                self.closed = False

            def connect(self, _path):
                return None

            def sendall(self, data):
                self.sent.append(data)

            def recv(self, _size):
                return b""

            def close(self):
                self.closed = True

        client_socket = ClientSocket()
        with patch.object(bridge.socket, "socket", return_value=client_socket), \
             patch.object(bridge.sys.stdin, "isatty", return_value=False), \
             patch.object(bridge.select, "select", return_value=([client_socket], [], [])), \
             patch.object(bridge.os, "getcwd", return_value="/workspace"), \
             patch.dict(bridge.os.environ, {"OPENHANDS_HOST_WORKSPACE_PATH": "/host", "PS1": "prompt"}):
            bridge.client("/tmp/terminal.sock")
        handshake = json.loads(client_socket.sent[0])
        self.assertEqual(handshake["cwd"], "/workspace")
        self.assertEqual(handshake["host_workspace"], "/host")
        self.assertEqual(handshake["env"]["PS1"], "prompt")
        self.assertTrue(client_socket.closed)

    def test_client_relays_stdin_and_socket_output_and_restores_tty(self):
        class ClientSocket:
            def __init__(self):
                self.sent = []
                self.closed = False
                self.responses = [b"terminal response", b""]

            def connect(self, _path):
                return None

            def sendall(self, data):
                self.sent.append(data)

            def recv(self, _size):
                return self.responses.pop(0)

            def close(self):
                self.closed = True

        class FakeStdin:
            @staticmethod
            def isatty():
                return True

            @staticmethod
            def fileno():
                return 9

        class FakeStdout:
            @staticmethod
            def fileno():
                return 1

        client_socket = ClientSocket()
        fake_stdin = FakeStdin()
        with patch.object(bridge.sys, "stdin", fake_stdin), \
             patch.object(bridge.sys, "stdout", FakeStdout()), \
             patch.object(bridge.socket, "socket", return_value=client_socket), \
             patch.object(bridge.termios, "tcgetattr", return_value=["saved"]), \
             patch.object(bridge.termios, "tcsetattr") as restore, \
             patch.object(tty, "setraw") as setraw, \
             patch.object(bridge.select, "select", side_effect=[
                 ([fake_stdin], [], []), ([client_socket], [], []), ([client_socket], [], [])
             ]), \
             patch.object(bridge.os, "read", return_value=b"typed input"), \
             patch.object(bridge.os, "write") as write:
            bridge.client("/tmp/terminal.sock")
        setraw.assert_called_once()
        restore.assert_called_once()
        self.assertIn(b"typed input", client_socket.sent)
        write.assert_called_once_with(1, b"terminal response")
        self.assertTrue(client_socket.closed)

    def test_client_exits_when_stdin_closes(self):
        class ClientSocket:
            closed = False

            def connect(self, _path):
                return None

            def sendall(self, _data):
                return None

            def close(self):
                self.closed = True

        class FakeStdin:
            @staticmethod
            def isatty():
                return False

            @staticmethod
            def fileno():
                return 9

        fake_stdin = FakeStdin()
        client_socket = ClientSocket()
        with patch.object(bridge.sys, "stdin", fake_stdin), \
             patch.object(bridge.socket, "socket", return_value=client_socket), \
             patch.object(bridge.select, "select", return_value=([fake_stdin], [], [])), \
             patch.object(bridge.os, "read", return_value=b""):
            bridge.client("/tmp/terminal.sock")
        self.assertTrue(client_socket.closed)

    def test_terminal_cleanup_escalates_after_grace_period(self):
        connection = FakeConnection((json.dumps({"cwd": str(REPO_ROOT)}) + "\n").encode())
        wait_results = [(0, None)] * 20 + [(23, 0)]
        with patch.object(bridge.pty, "fork", return_value=(23, 77)), \
             patch.object(bridge.fcntl, "ioctl"), \
             patch.object(bridge.select, "select", side_effect=OSError("select failed")), \
             patch.object(bridge.os, "waitpid", side_effect=wait_results), \
             patch.object(bridge.os, "killpg") as killpg, \
             patch.object(bridge.os, "close"):
            bridge.handle_connection(connection, str(REPO_ROOT))
        self.assertEqual(killpg.call_count, 2)
        self.assertEqual(killpg.call_args_list[0].args[1], bridge.signal.SIGTERM)
        self.assertEqual(killpg.call_args_list[1].args[1], bridge.signal.SIGKILL)
        self.assertIn(b"select failed", b"".join(connection.sent))

    def test_cli_dispatches_client_and_reports_usage(self):
        class ClientSocket:
            def __init__(self):
                self.sent = []
                self.closed = False

            def connect(self, _path):
                return None

            def sendall(self, data):
                self.sent.append(data)

            def recv(self, _size):
                return b""

            def close(self):
                self.closed = True

        client_socket = ClientSocket()
        with patch.object(bridge.sys, "argv", [str(SCRIPT), "client"]), \
             patch.object(bridge.socket, "socket", return_value=client_socket), \
             patch.object(bridge.sys.stdin, "isatty", return_value=False), \
             patch.object(bridge.select, "select", return_value=([client_socket], [], [])):
            runpy.run_path(str(SCRIPT), run_name="__main__")
        self.assertTrue(client_socket.closed)
        with patch.object(bridge.sys, "argv", [str(SCRIPT)]), self.assertRaises(SystemExit) as error:
            runpy.run_path(str(SCRIPT), run_name="__main__")
        self.assertIn("usage:", str(error.exception))


if __name__ == "__main__":
    unittest.main()
