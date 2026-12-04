import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/configure-openhands-mcp.py"
spec = importlib.util.spec_from_file_location("configure_openhands_mcp", SCRIPT)
mcp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mcp)


class MCPConfigurationTests(unittest.TestCase):
    def test_optional_failure_disables_existing_server_and_continues(self):
        with patch.object(mcp, "save_server", side_effect=mcp.MCPUnavailable("offline")), \
             patch.object(mcp, "persist_server") as disable:
            mcp.save_optional_server("optional", {"transport": "stdio"})
        disable.assert_called_once_with("optional", {"transport": "stdio", "enabled": False})

    def test_configuration_api_failure_is_not_suppressed(self):
        with patch.object(mcp, "save_server", side_effect=RuntimeError("API failure")), \
             patch.object(mcp, "persist_server") as disable:
            with self.assertRaisesRegex(RuntimeError, "API failure"):
                mcp.save_optional_server("optional", {"transport": "stdio"})
        disable.assert_not_called()

    def test_server_failure_does_not_log_provider_error_or_secrets(self):
        with patch.object(mcp, "request_json", return_value={"ok": False, "error": "secret-token"}):
            with self.assertRaises(mcp.MCPUnavailable) as error:
                mcp.test_server("example", {"transport": "stdio"})
        self.assertNotIn("secret-token", str(error.exception))

    def test_duplicate_manifest_ids_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            executable = root / "server"
            executable.touch()
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps([{"id": "x", "command": str(executable)}] * 2))
            with patch.object(mcp, "MCP_MANIFEST", manifest), patch.object(mcp, "NPM_BIN_DIR", root):
                with self.assertRaisesRegex(RuntimeError, "duplicate"):
                    mcp.load_installed_servers()

    def test_invalid_manifest_fails_before_settings_change(self):
        with patch.object(mcp, "load_installed_servers", side_effect=RuntimeError("invalid")), \
             patch.object(mcp, "save_server") as save:
            with self.assertRaisesRegex(RuntimeError, "invalid"):
                mcp.configure()
        save.assert_not_called()

    def test_serena_enables_python_only_for_empty_language_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".serena").mkdir()
            (root / ".serena/project.yml").write_text("language_servers: []\n")
            local = root / ".serena/project.local.yml"
            local.write_text("encoding: utf-8\n")
            mcp.ensure_serena_python_project(Path("/unused/serena"), root)
            self.assertIn("python", local.read_text())
            self.assertIn("encoding", local.read_text())
            local.write_text("language_servers: [rust]\n")
            mcp.ensure_serena_python_project(Path("/unused/serena"), root)
            self.assertEqual(local.read_text(), "language_servers: [rust]\n")


if __name__ == "__main__":
    unittest.main()
