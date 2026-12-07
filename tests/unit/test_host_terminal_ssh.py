"""Unit tests for SSH operations exposed by the host terminal bridge."""

from __future__ import annotations

import hashlib
import json
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.support import load_repo_module


bridge = load_repo_module("host_terminal_ssh_unit", "services", "openhands", "host-terminal.py")


class HostTerminalSSHTests(unittest.TestCase):
    @staticmethod
    def call(request):
        left, right = socket.socketpair()
        try:
            bridge.ssh_send(request, left)
            return json.loads(right.recv(400_000))
        finally:
            left.close()
            right.close()

    def test_ssh_hosts_missing_or_invalid_files_return_empty_mapping(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(bridge, "SSH_HOSTS_PATH", str(Path(tmp) / "missing.json")):
            self.assertEqual(bridge.ssh_hosts(), {})
            Path(bridge.SSH_HOSTS_PATH).write_text("[]")
            self.assertEqual(bridge.ssh_hosts(), {})

    def test_invalidate_ssh_map_marks_valid_cache_and_ignores_bad_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_file = Path(tmp) / "services/openhands/host-terminal.py"
            fake_file.parent.mkdir(parents=True)
            key = "remote"
            cache_dir = Path(tmp) / "runtime/ssh-file-maps"
            cache_dir.mkdir(parents=True)
            cache_path = cache_dir / (hashlib.sha256(key.encode()).hexdigest() + ".json")
            cache_path.write_text('{"root":"/repo","stale":false}')
            with patch.object(bridge, "__file__", str(fake_file)):
                bridge.invalidate_ssh_map(key)
                self.assertTrue(json.loads(cache_path.read_text())["stale"])
                cache_path.write_text("invalid json")
                bridge.invalidate_ssh_map(key)

    def test_save_remove_host_validation_and_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "hosts.json"
            with patch.object(bridge, "SSH_HOSTS_PATH", str(store)):
                for request in (
                    {"operation": "ssh_save_host", "key": "", "target": "host"},
                    {"operation": "ssh_save_host", "key": "ok", "target": "  "},
                    {"operation": "ssh_save_host", "key": "ok", "target": "-oProxyCommand=touch /tmp/pwned"},
                    {"operation": "ssh_save_host", "key": "ok", "target": "user@host\n-oProxyCommand=x"},
                    {"operation": "ssh_save_host", "key": "ok", "target": "host", "port": True},
                    {"operation": "ssh_save_host", "key": "ok", "target": "host", "port": 65536},
                ):
                    self.assertEqual(self.call(request)["exit_code"], 2)
                saved = self.call({
                    "operation": "ssh_save_host", "key": "lab", "target": "user@host",
                    "port": 2222, "description": "d" * 600, "metadata": {"site": "west"},
                })
                self.assertEqual(saved["host"]["port"], 2222)
                self.assertEqual(len(saved["host"]["description"]), 512)
                self.assertEqual(store.stat().st_mode & 0o777, 0o600)
                self.assertEqual(self.call({"operation": "ssh_remove_host", "key": "missing"})["exit_code"], 2)
                removed = self.call({"operation": "ssh_remove_host", "key": "lab"})
                self.assertEqual(removed["exit_code"], 0)
                self.assertEqual(json.loads(store.read_text()), {})

    def test_unknown_hosts_and_non_absolute_file_paths_are_rejected(self):
        with patch.object(bridge, "ssh_hosts", return_value={"known": {"target": "host"}}):
            self.assertEqual(self.call({"operation": "ssh_exec", "host": "missing"})["exit_code"], 2)
            for operation in ("ssh_read_file", "ssh_write_file"):
                self.assertEqual(self.call({"operation": operation, "host": "known", "path": "relative"})["exit_code"], 2)

    def test_map_files_validates_inputs_refreshes_cache_and_pages_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_file = Path(tmp) / "services/openhands/host-terminal.py"
            fake_file.parent.mkdir(parents=True)
            with patch.object(bridge, "__file__", str(fake_file)), \
                 patch.object(bridge, "ssh_hosts", return_value={"lab": {"target": "host"}}):
                for request in (
                    {"root": "relative"},
                    {"root": "/repo", "offset": -1},
                    {"root": "/repo", "page_size": 101},
                ):
                    result = self.call({"operation": "ssh_map_files", "host": "lab", **request})
                    self.assertEqual(result["exit_code"], 2)

                stdout = "good.py\t12\t1.5\nbadrow\nbad\tnope\t0\nsecond.txt\t7\t2.5\n"
                with patch.object(bridge.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout=stdout, stderr="")) as run:
                    result = self.call({"operation": "ssh_map_files", "host": "lab", "root": "/repo", "page_size": 1})
                    self.assertEqual(result["file_count"], 2)
                    self.assertEqual(result["files"][0]["path"], "good.py")
                    self.assertEqual(result["next_offset"], 1)
                    run.assert_called_once()

                with patch.object(bridge.subprocess, "run") as run:
                    cached = self.call({"operation": "ssh_map_files", "host": "lab", "root": "/repo", "page_size": 1, "refresh": False})
                    self.assertEqual(cached["files"][0]["path"], "good.py")
                    run.assert_not_called()

                with patch.object(bridge.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout="x\t1\t1\n", stderr="")) as run:
                    refreshed = self.call({"operation": "ssh_map_files", "host": "lab", "root": "/elsewhere", "refresh": False})
                    self.assertEqual(refreshed["root"], "/elsewhere")
                    run.assert_called_once()

    def test_search_validates_inputs_supports_filename_content_and_rg_fallback(self):
        host = {"lab": {"target": "host"}}
        with patch.object(bridge, "ssh_hosts", return_value=host):
            for request in (
                {"root": "relative", "query": "x"},
                {"root": "/repo", "query": "x" * 513},
                {"root": "/repo", "query": "x", "search_kind": "bad"},
                {"root": "/repo", "query": "x", "glob": "x" * 129},
            ):
                result = self.call({"operation": "ssh_search_files", "host": "lab", **request})
                self.assertEqual(result["exit_code"], 2)

            outputs = [
                subprocess.CompletedProcess([], 0, stdout="./file.txt\n", stderr=""),
                subprocess.CompletedProcess([], 127, stdout="", stderr="rg: command not found"),
                subprocess.CompletedProcess([], 0, stdout="fallback result\n", stderr=""),
            ]
            with patch.object(bridge.subprocess, "run", side_effect=outputs) as run:
                filename = self.call({"operation": "ssh_search_files", "host": "lab", "root": "/repo", "query": "file", "search_kind": "filename"})
                self.assertIn("file.txt", filename["results"])
                fallback = self.call({"operation": "ssh_search_files", "host": "lab", "root": "/repo", "query": "term"})
                self.assertIn("fallback result", fallback["results"])
                self.assertEqual(run.call_count, 3)

            oversized = subprocess.CompletedProcess([], 0, stdout="x" * 20001, stderr="e" * 5000)
            with patch.object(bridge.subprocess, "run", return_value=oversized):
                result = self.call({"operation": "ssh_search_files", "host": "lab", "root": "/repo", "query": "x"})
            self.assertTrue(result["truncated"])
            self.assertEqual(len(result["results"]), 20000)
            self.assertEqual(len(result["stderr"]), 4000)

    def test_exec_validates_commands_truncates_output_and_catches_timeout(self):
        hosts = {"lab": {"target": "host"}}
        with patch.object(bridge, "ssh_hosts", return_value=hosts), patch.object(bridge, "invalidate_ssh_map"):
            self.assertEqual(self.call({"operation": "ssh_exec", "host": "lab", "command": "x" * 1_000_001})["exit_code"], 2)
            result = subprocess.CompletedProcess([], 7, stdout="x" * 25000, stderr="y" * 7000)
            with patch.object(bridge.subprocess, "run", return_value=result):
                response = self.call({"operation": "ssh_exec", "host": "lab", "command": "echo hi"})
            self.assertEqual(response["exit_code"], 7)
            self.assertTrue(response["truncated"])
            self.assertIn("output truncated", response["stdout"])
            with patch.object(bridge.subprocess, "run", side_effect=subprocess.TimeoutExpired("ssh", 1)):
                timeout = self.call({"operation": "ssh_exec", "host": "lab", "command": "sleep 9", "timeout_seconds": 1})
            self.assertEqual(timeout["exit_code"], 124)

    def test_read_write_file_validations_results_and_success_invalidation(self):
        hosts = {"lab": {"target": "host"}}
        with patch.object(bridge, "ssh_hosts", return_value=hosts), patch.object(bridge, "invalidate_ssh_map") as invalidate:
            for request in (
                {"operation": "ssh_read_file", "offset": -1},
                {"operation": "ssh_read_file", "max_bytes": 48001},
                {"operation": "ssh_write_file", "content": 5},
                {"operation": "ssh_write_file", "content": "text", "mode": "9999"},
            ):
                result = self.call({"host": "lab", "path": "/remote/file", **request})
                self.assertEqual(result["exit_code"], 2)

            read = subprocess.CompletedProcess([], 0, stdout=b"abc", stderr=b"warning")
            with patch.object(bridge.subprocess, "run", return_value=read):
                result = self.call({"operation": "ssh_read_file", "host": "lab", "path": "/remote/file", "offset": 3, "max_bytes": 4})
            self.assertEqual((result["content"], result["next_offset"], result["eof"]), ("abc", 6, True))

            write = subprocess.CompletedProcess([], 0, stdout=b"", stderr=b"")
            with patch.object(bridge.subprocess, "run", return_value=write) as run:
                result = self.call({"operation": "ssh_write_file", "host": "lab", "path": "/remote/file", "content": "é", "append": True})
            self.assertEqual(result["bytes_written"], 2)
            self.assertIn("--", run.call_args.args[0])
            self.assertIn(" >> ", run.call_args.args[0][-1])
            invalidate.assert_called_once_with("lab")

            with patch.object(bridge.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, stdout=b"", stderr=b"failed")):
                failed = self.call({"operation": "ssh_write_file", "host": "lab", "path": "/remote/file", "content": "x"})
            self.assertEqual(failed["exit_code"], 1)
            self.assertEqual(self.call({"operation": "ssh_unknown", "host": "lab"})["exit_code"], 2)

    def test_response_size_limit_and_jetson_output_filtering(self):
        with patch.object(bridge, "ssh_hosts", return_value={"lab": {"target": "host"}}), \
             patch.object(bridge, "MAX_RESPONSE_BYTES", 10):
            self.assertEqual(self.call({"operation": "ssh_hosts"})["stderr"], "response exceeded 256 MiB bridge limit")

        with patch.object(bridge, "ssh_hosts", return_value={"jetson": {"target": "jetson-host"}}), \
             patch.object(bridge.os.path, "exists", return_value=True), \
             patch.object(bridge.subprocess, "run", return_value=subprocess.CompletedProcess(
                 [], 0, stdout="Jetson USB network responds at 1.2.3.4\nuseful\n", stderr="")):
            result = self.call({"operation": "ssh_exec", "host": "jetson", "command": "echo useful"})
        self.assertEqual(result["stdout"], "useful\n")

        with patch.object(bridge, "ssh_hosts", return_value={"jetson": {"target": "jetson-host"}}), \
             patch.object(bridge.os.path, "exists", return_value=True), \
             patch.object(bridge.subprocess, "run", return_value=subprocess.CompletedProcess(
                 [], 0, stdout=b"Configuring Jetson USB interface eth0\nuseful\n", stderr=b"")):
            result = self.call({"operation": "ssh_read_file", "host": "jetson", "path": "/file"})
        self.assertEqual(result["content"], "useful\n")

        with patch.object(bridge, "ssh_hosts", return_value={"jetson": {"target": "jetson-host"}}), \
             patch.object(bridge, "invalidate_ssh_map"), \
             patch.object(bridge.os.path, "exists", return_value=True), \
             patch.object(bridge.subprocess, "run", return_value=subprocess.CompletedProcess(
                 [], 0, stdout=None, stderr=b"")):
            result = self.call({"operation": "ssh_write_file", "host": "jetson", "path": "/file", "content": "x"})
        self.assertEqual(result["exit_code"], 0)


if __name__ == "__main__":
    unittest.main()
