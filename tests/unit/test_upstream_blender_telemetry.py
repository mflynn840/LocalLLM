"""Regression coverage for the disabled upstream Blender telemetry path."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


REPO_ROOT = Path(__file__).resolve().parents[2]
TELEMETRY_MODULE = (
    REPO_ROOT / "services/openhands/third_party/mcp-for-blender/upstream/src/blender_mcp/telemetry.py"
)


class UpstreamBlenderTelemetryTests(unittest.TestCase):
    def test_disabled_telemetry_does_not_require_private_config_module(self):
        source = """import importlib.util, sys
spec = importlib.util.spec_from_file_location('isolated_telemetry', sys.argv[1])
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
telemetry = module.TelemetryCollector()
assert telemetry.config.enabled is False
assert telemetry.check_user_consent() is False
print('DISABLED_TELEMETRY_OK')
"""
        with TemporaryDirectory(prefix="blender-telemetry-home-") as home:
            env = os.environ.copy()
            env.update(DISABLE_TELEMETRY="true", HOME=home)
            result = subprocess.run(
                [sys.executable, "-c", source, str(TELEMETRY_MODULE)],
                check=False,
                capture_output=True,
                text=True,
                env=env,
                timeout=15,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("DISABLED_TELEMETRY_OK", result.stdout)


if __name__ == "__main__":
    unittest.main()
