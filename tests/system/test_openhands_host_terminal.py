"""Integration coverage for the private WSL terminal bridge."""

from __future__ import annotations

import json
import select
import shlex
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from tests.support import REPO_ROOT


ROOT = REPO_ROOT
SERVER = ROOT / "services/openhands/host-terminal.py"


class HostTerminalIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory(prefix="openhands-host-terminal-")
        cls.root = Path(cls.tmp.name)
        cls.socket_path = str(cls.root / "terminal.sock")
        cls.server = subprocess.Popen(
            [sys.executable, str(SERVER), "serve", cls.socket_path, str(cls.root)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.monotonic() + 5
        while not Path(cls.socket_path).exists() and time.monotonic() < deadline:
            if cls.server.poll() is not None:
                raise RuntimeError(cls.server.stderr.read())
            time.sleep(0.02)
        if not Path(cls.socket_path).exists():
            raise RuntimeError("host-terminal socket did not start")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.terminate()
        try:
            cls.server.wait(timeout=3)
        except subprocess.TimeoutExpired:
            cls.server.kill()
            cls.server.wait(timeout=3)
        cls.tmp.cleanup()

    def connect(self, cwd: Path | None = None, env: dict[str, str] | None = None) -> socket.socket:
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connection.settimeout(5)
        connection.connect(self.socket_path)
        request = {"cwd": str(cwd or self.root)}
        if env is not None:
            request["env"] = env
        connection.sendall((json.dumps(request) + "\n").encode())
        # Wait for the interactive login shell prompt before sending commands.
        # Otherwise PTY input can be echoed during shell startup and buffered
        # for execution only after the prompt appears.
        end = time.monotonic() + 15
        startup = bytearray()
        while b"$ " not in startup and time.monotonic() < end:
            readable, _, _ = select.select([connection], [], [], 0.1)
            if readable:
                chunk = connection.recv(4096)
                if not chunk:
                    break
                startup.extend(chunk)
        if b"$ " not in startup:
            connection.close()
            raise RuntimeError("host shell did not reach an interactive prompt")
        return connection

    @staticmethod
    def receive_until(connection: socket.socket, marker: str, timeout: float = 5) -> str:
        end = time.monotonic() + timeout
        data = bytearray()
        while data.count(marker.encode()) < 2 and time.monotonic() < end:
            readable, _, _ = select.select([connection], [], [], 0.1)
            if readable:
                chunk = connection.recv(4096)
                if not chunk:
                    break
                data.extend(chunk)
        return data.decode("utf-8", "replace")

    def run_commands(self, connection: socket.socket, commands: str, marker: str) -> str:
        connection.sendall(commands.encode() + b"\n")
        result = self.receive_until(connection, marker)
        self.assertIn(marker, result, result[-1000:])
        return result

    def test_host_shell_filesystem_tools_environment_and_interactive_input(self) -> None:
        outside = self.root / "outside.txt"
        cwd = self.root / "project"
        cwd.mkdir()
        connection = self.connect(cwd)
        try:
            result = self.run_commands(
                connection,
                "export OH_TEST_STATE=kept; printf 'CREATE\\n' > ../outside.txt; "
                "printf 'first:%s:%s\\n' \"$OH_TEST_STATE\" \"$PWD\"; "
                "printf 'TOOLS:%s:%s\\n' \"$(command -v bash)\" \"$(command -v git)\"; "
                "printf 'READY_FOR_INPUT\\n'",
                "READY_FOR_INPUT",
            )
            self.assertIn(str(cwd), result)
            self.assertIn("TOOLS:/", result)
            connection.sendall(
                b"python3 -c 'print(\"INPUT_READY\"); print(\"INPUT_VALUE:\" + input())'\n"
            )
            interaction = self.receive_until(connection, "INPUT_READY")
            self.assertIn("INPUT_READY", interaction)
            connection.sendall(b"interactive-value\n")
            interaction += self.receive_until(connection, "INPUT_VALUE:interactive-value")
            self.assertIn("INPUT_VALUE:interactive-value", interaction)
            result = self.run_commands(
                connection,
                "printf 'PERSIST:%s:%s\\n' \"$OH_TEST_STATE\" \"$(cat ../outside.txt)\"; "
                "printf 'E2E_HOST_TERMINAL_DONE\\n'",
                "E2E_HOST_TERMINAL_DONE",
            )
            self.assertIn("PERSIST:kept:CREATE", result)
            self.assertTrue(outside.is_file())
        finally:
            connection.close()

    def test_background_process_timeout_exit_code_and_mounted_filesystem(self) -> None:
        connection = self.connect()
        try:
            mounted = "/mnt/c" if Path("/mnt/c").is_dir() else "/"
            result = self.run_commands(
                connection,
                "sleep 30 & child=$!; kill $child; wait $child 2>/dev/null; "
                "printf 'BACKGROUND:%s\\n' \"$?\"; "
                "timeout 1 sleep 4; printf 'TIMEOUT:%s\\n' \"$?\"; "
                f"test -d {mounted}; printf 'MOUNTED:%s\\n' \"$?\"; "
                "sh -c 'exit 23'; printf 'EXIT:%s\\n' \"$?\"; "
                "printf 'E2E_HOST_TERMINAL_DIAGNOSTICS_DONE\\n'",
                "E2E_HOST_TERMINAL_DIAGNOSTICS_DONE",
            )
            self.assertIn("TIMEOUT:124", result)
            self.assertIn("MOUNTED:0", result)
            self.assertIn("EXIT:23", result)
            self.assertIn("BACKGROUND:", result)
        finally:
            connection.close()

    def test_shell_color_and_pager_settings_reach_host_terminal(self) -> None:
        connection = self.connect(env={
            "NO_COLOR": "1",
            "FORCE_COLOR": "0",
            "PAGER": "cat",
            "GIT_PAGER": "cat",
            "TERM": "dumb",
            "COLUMNS": "120",
            "LINES": "40",
            "CLICOLOR": "0",
            "CLICOLOR_FORCE": "0",
            "LS_COLORS": "",
        })
        try:
            result = self.run_commands(
                connection,
                "python3 -c 'import os; assert os.environ.get(\"NO_COLOR\") == \"1\"; "
                "assert os.environ.get(\"FORCE_COLOR\") == \"0\"; "
                "assert os.environ.get(\"PAGER\") == \"cat\"; "
                "assert os.environ.get(\"GIT_PAGER\") == \"cat\"; "
                "assert os.environ.get(\"TERM\") == \"dumb\"; "
                "assert os.environ.get(\"COLUMNS\") == \"120\"; "
                "assert os.environ.get(\"LINES\") == \"40\"; "
                "assert os.environ.get(\"CLICOLOR_FORCE\") == \"0\"; "
                "import subprocess; assert subprocess.check_output([\"tput\",\"cols\"], text=True).strip() == \"120\"; "
                "assert subprocess.check_output([\"stty\",\"size\"], text=True).strip() == \"40 120\"; "
                "print(\"SHELL_ENV_OK\")'; "
                "git -C " + shlex.quote(str(ROOT)) + " log --oneline -3; "
                "grep --color=auto 'a' <<< 'a'; "
                "python3 -c 'print(\"E2E_SHELL_COLOR_PAGER_DONE\")'",
                "E2E_SHELL_COLOR_PAGER_DONE",
            )
            self.assertIn("SHELL_ENV_OK", result)
            self.assertIn("E2E_SHELL_COLOR_PAGER_DONE", result)
            self.assertNotRegex(result, r"\x1b\[[0-?]*[ -/]*[@-~]")
            self.assertNotIn("Traceback", result)
        finally:
            connection.close()

    def test_slow_command_does_not_bleed_into_next_pty_command(self) -> None:
        connection = self.connect()
        try:
            connection.sendall(
                b"sleep 15 && python3 -c 'print(\"PTY_FIRST_DONE\")'\n"
            )
            first = self.receive_until(connection, "PTY_FIRST_DONE", timeout=20)
            self.assertIn("PTY_FIRST_DONE", first)

            second = self.run_commands(
                connection,
                "python3 -c 'print(\"PTY_NEXT_CLEAN\")'",
                "PTY_NEXT_CLEAN",
            )
            self.assertNotIn("__OH_COMMAND_FINISHED_", second)
            self.assertIn("PTY_NEXT_CLEAN", second)
        finally:
            connection.close()

    def test_idle_persistent_session_does_not_block_another_conversation(self) -> None:
        first = self.connect()
        second = self.connect()
        try:
            result = self.run_commands(
                second, "printf 'SECOND_SESSION_READY\\n'", "SECOND_SESSION_READY"
            )
            self.assertIn("SECOND_SESSION_READY", result)
        finally:
            first.close()
            second.close()

    def test_json_handshake_and_first_shell_input_may_share_one_packet(self) -> None:
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connection.settimeout(5)
        connection.connect(self.socket_path)
        request = json.dumps({"cwd": str(self.root)}).encode() + b"\n"
        first_input = b"printf 'COALESCED_FIRST_COMMAND\\n'\n"
        connection.sendall(request + first_input)
        try:
            output = self.receive_until(connection, "COALESCED_FIRST_COMMAND")
            self.assertIn("COALESCED_FIRST_COMMAND", output)
        finally:
            connection.close()

    def test_malformed_request_returns_error_without_stopping_server(self) -> None:
        bad = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        bad.settimeout(2)
        bad.connect(self.socket_path)
        bad.sendall(b"not-json\n")
        response = bad.recv(1024)
        bad.close()
        self.assertTrue(response)
        self.assertIsNone(self.server.poll())


if __name__ == "__main__":
    unittest.main()
