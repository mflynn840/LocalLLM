"""Exercise SSH command serialization without requiring an SSH server."""

import importlib.util
import json
import socket
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch


path = Path(__file__).resolve().parents[1] / "services/openhands/host-terminal.py"
spec = importlib.util.spec_from_file_location("host_terminal_ssh_test", path)
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


class SSHCommandTests(unittest.TestCase):
    def test_remote_shell_receives_complete_script_as_one_argument(self):
        real_run = subprocess.run

        def fake_ssh(argv, **kwargs):
            self.assertEqual(argv[0], "ssh")
            # ssh concatenates command arguments and the remote login shell
            # parses that string before starting bash.
            return real_run(["sh", "-c", " ".join(argv[9:])], **kwargs)

        left, right = socket.socketpair()
        self.addCleanup(left.close)
        self.addCleanup(right.close)
        command = "printf '%s\\n' 'a b' \"$(printf 'c d')\"; exit 23"
        with patch.object(bridge, "ssh_hosts", return_value={"test": {"target": "test"}}), \
                patch.object(bridge, "invalidate_ssh_map"), \
                patch.object(bridge.subprocess, "run", side_effect=fake_ssh):
            bridge.ssh_send({"operation": "ssh_exec", "host": "test", "command": command}, left)
        result = json.loads(right.recv(4096))
        self.assertEqual(result["exit_code"], 23)
        self.assertEqual(result["stdout"], "a b\nc d\n")


if __name__ == "__main__":
    unittest.main()
