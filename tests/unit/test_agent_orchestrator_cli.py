"""CLI argument and JSON output tests for the planner-worker runner."""

from __future__ import annotations

import contextlib
import io
import json
import runpy
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.support import REPO_ROOT, load_repo_module


service_dir = REPO_ROOT / "services/agent-orchestrator"
with patch.object(sys, "path", [str(service_dir), *sys.path]):
    cli = load_repo_module("agent_orchestrator_cli_tests", "services", "agent-orchestrator", "cli.py")


class AgentOrchestratorCLITests(unittest.TestCase):
    def test_main_forwards_options_and_prints_json_result(self):
        output = io.StringIO()
        with patch.object(cli, "run", return_value={"status": "complete", "steps": []}) as run, \
             contextlib.redirect_stdout(output):
            cli.main(["inspect the queue", "--mode", "wsl", "--max-reviews", "3", "--resume", "session-1"])
        run.assert_called_once_with("inspect the queue", "wsl", 3, "session-1")
        self.assertEqual(json.loads(output.getvalue()), {"status": "complete", "steps": []})

    def test_module_entrypoint_runs_the_cli(self):
        output = io.StringIO()
        runner = types.ModuleType("orchestrator")
        runner.run = lambda *args: {"args": args}
        with patch.dict(sys.modules, {"orchestrator": runner}), \
             patch.object(sys, "argv", [str(cli.__file__), "goal"]), \
             contextlib.redirect_stdout(output):
            runpy.run_path(cli.__file__, run_name="__main__")
        self.assertEqual(json.loads(output.getvalue()), {"args": ["goal", "docker", 12, None]})

    def test_main_rejects_unknown_worker_modes(self):
        with self.assertRaises(SystemExit) as error:
            cli.main(["task", "--mode", "remote"])
        self.assertEqual(error.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
