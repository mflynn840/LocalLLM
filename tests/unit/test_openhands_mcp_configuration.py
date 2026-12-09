import os
import json
import hashlib
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from unittest.mock import Mock, patch
from io import BytesIO
from tests.support import load_repo_module


mcp = load_repo_module(
    "configure_openhands_mcp", "scripts", "openhands", "configure-openhands-mcp.py"
)


def parse_vendor_manifest_entry(entry: str) -> tuple[str, str]:
    """Accept sha256sum's spaced format and older hash-prefixed manifests."""
    expected, relative_path = entry[:64], entry[64:].lstrip()
    if len(expected) != 64 or not relative_path:
        raise ValueError(f"invalid vendor manifest entry: {entry!r}")
    return expected, relative_path


class MCPConfigurationTests(unittest.TestCase):
    def test_lazy_tool_reindexes_before_registering_stdio_server(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            binary = root / "lazy-tool"
            config = root / "lazy-tool.yaml"
            binary.touch()
            config.touch()
            with patch.object(mcp, "LAZY_TOOL_BIN", binary), patch.object(mcp, "LAZY_TOOL_CONFIG", config), \
                 patch.object(mcp.subprocess, "run") as run, patch.object(mcp, "save_optional_server") as save, \
                 patch.dict(os.environ, {"OPENHANDS_MEMORY_MCP_API_KEY": "test-memory-key"}):
                mcp.configure_lazy_tools()
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], [str(binary), "--config", str(config), "reindex"])
        self.assertNotIn("LAZY_TOOL_CONFIG", run.call_args.kwargs["env"])
        self.assertEqual(run.call_args.kwargs["env"]["OPENHANDS_MEMORY_MCP_API_KEY"], "test-memory-key")
        self.assertEqual(run.call_args.kwargs["timeout"], 300)
        self.assertEqual(save.call_args.args[0], "lazy-tools")
        server = save.call_args.args[1]
        self.assertEqual(server["command"], str(binary))
        self.assertEqual(server["args"], ["--config", str(config), "serve"])
        self.assertNotIn("LAZY_TOOL_CONFIG", server["env"])
        self.assertEqual(server["env"]["OPENHANDS_MEMORY_MCP_API_KEY"], "test-memory-key")
        self.assertTrue(server["enabled"])

    def test_lazy_tool_reindex_failure_disables_server_without_leaking_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            binary = root / "lazy-tool"
            config = root / "lazy-tool.yaml"
            binary.touch()
            config.touch()
            error = mcp.subprocess.CalledProcessError(1, [str(binary), "reindex"], stderr="secret-token")
            with patch.object(mcp, "LAZY_TOOL_BIN", binary), patch.object(mcp, "LAZY_TOOL_CONFIG", config), \
                 patch.object(mcp.subprocess, "run", side_effect=error), patch.object(mcp, "persist_server") as persist, \
                 patch.dict(os.environ, {"OPENHANDS_MEMORY_MCP_API_KEY": "test-memory-key"}):
                mcp.configure_lazy_tools()
        self.assertFalse(persist.call_args.args[1]["enabled"])

    def test_lazy_tool_disables_when_memory_credential_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            binary = root / "lazy-tool"
            config = root / "lazy-tool.yaml"
            binary.touch()
            config.touch()
            with patch.object(mcp, "LAZY_TOOL_BIN", binary), patch.object(mcp, "LAZY_TOOL_CONFIG", config), \
                 patch.object(mcp.subprocess, "run") as run, patch.object(mcp, "persist_server") as persist, \
                 patch.dict(os.environ, {}, clear=True):
                mcp.configure_lazy_tools()
        run.assert_not_called()
        self.assertFalse(persist.call_args.args[1]["enabled"])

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

    def test_session_headers_reads_environment_or_private_key_file(self):
        with patch.dict(os.environ, {"SESSION_API_KEY": " env-key \n"}):
            self.assertEqual(mcp.session_headers(), {"X-Session-API-Key": "env-key"})
        with tempfile.TemporaryDirectory() as tmp:
            key_file = Path(tmp) / "api-key.txt"
            key_file.write_text("file-key\n")
            with patch.dict(os.environ, {}, clear=True), patch.object(mcp, "SESSION_KEY_PATH", key_file):
                self.assertEqual(mcp.session_headers(), {"X-Session-API-Key": "file-key"})
        with patch.dict(os.environ, {}, clear=True), patch.object(mcp, "SESSION_KEY_PATH", Path("/missing/key")):
            with self.assertRaisesRegex(RuntimeError, "SESSION_API_KEY is unavailable"):
                mcp.session_headers()

    def test_request_json_sets_headers_and_sanitizes_http_errors(self):
        payload = {"enabled": True}
        response = BytesIO(b'{"ok": true}')
        with patch.object(mcp, "session_headers", return_value={"X-Session-API-Key": "key"}), \
             patch.object(mcp.urllib.request, "urlopen", return_value=response) as urlopen:
            self.assertEqual(mcp.request_json("/api/test", method="PATCH", payload=payload), {"ok": True})
        request = urlopen.call_args.args[0]
        self.assertEqual(request.method, "PATCH")
        self.assertEqual(json.loads(request.data), payload)
        self.assertEqual(request.get_header("Content-type"), "application/json")
        error = HTTPError("http://local", 503, "private endpoint", {}, None)
        with patch.object(mcp, "session_headers", return_value={}), \
             patch.object(mcp.urllib.request, "urlopen", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "HTTP 503") as caught:
                mcp.request_json("/api/secret", method="GET")
        self.assertNotIn("private endpoint", str(caught.exception))

    def test_current_servers_uses_the_settings_mcp_configuration(self):
        with patch.object(mcp, "request_json", return_value={"agent_settings": {"mcp_config": {"one": {}}}}):
            self.assertEqual(mcp.current_servers(), {"one": {}})
        with patch.object(mcp, "request_json", return_value={}):
            self.assertEqual(mcp.current_servers(), {})

    def test_save_server_tests_the_provider_then_persists_and_reports_tools(self):
        with patch.object(mcp, "test_server", return_value=["one", "two"]) as test_server, \
             patch.object(mcp, "persist_server") as persist:
            mcp.save_server("local", {"transport": "stdio"})
        test_server.assert_called_once_with("local", {"transport": "stdio"}, wait=False)
        persist.assert_called_once_with("local", {"transport": "stdio"})

    def test_server_testing_retries_remote_and_persists_existing_or_new_configs(self):
        with patch.object(mcp, "request_json", side_effect=[{"ok": False}, {"ok": True, "tools": ["one"]}]) as request, \
             patch.object(mcp.time, "sleep") as sleep:
            self.assertEqual(mcp.test_server("remote", {"transport": "streamable-http", "timeout": 30}, wait=True), ["one"])
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args.kwargs["payload"]["server"]["type"], "streamable-http")
        sleep.assert_called_once_with(1)

        with patch.object(mcp, "current_servers", return_value={"name/with space": {}}), \
             patch.object(mcp, "request_json") as request:
            mcp.persist_server("name/with space", {"enabled": True})
        self.assertEqual(request.call_args.args[0], "/api/settings/mcp/name%2Fwith%20space")
        self.assertEqual(request.call_args.kwargs["method"], "PATCH")
        with patch.object(mcp, "current_servers", return_value={}), patch.object(mcp, "request_json") as request:
            mcp.persist_server("fresh", {"enabled": True})
        self.assertEqual(request.call_args.kwargs["method"], "POST")

    def test_enabled_server_changes_are_skipped_when_missing(self):
        with patch.object(mcp, "current_servers", return_value={}), patch.object(mcp, "request_json") as request:
            mcp.set_enabled("optional", False)
        request.assert_not_called()
        with patch.object(mcp, "current_servers", return_value={"optional/name": {}}), patch.object(mcp, "request_json") as request:
            mcp.set_enabled("optional/name", True)
        self.assertEqual(request.call_args.args[0], "/api/settings/mcp/optional%2Fname")

    def test_serena_project_creation_and_empty_base_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def create_project(_argv, **_kwargs):
                project = root / ".serena/project.yml"
                project.parent.mkdir(parents=True, exist_ok=True)
                project.write_text("language_servers: []\n")

            with patch.object(mcp.subprocess, "run", side_effect=create_project) as run:
                mcp.ensure_serena_python_project(Path("/serena"), root)
            run.assert_called_once()
            self.assertIn("python", (root / ".serena/project.local.yml").read_text())

            (root / ".serena/project.yml").write_text("language_servers: []\n")
            local = root / ".serena/project.local.yml"
            with patch.object(mcp.subprocess, "run") as run:
                mcp.ensure_serena_python_project(Path("/serena"), root)
            run.assert_not_called()
            self.assertIn("python", local.read_text())

    def test_installed_manifest_validates_records_and_returns_executable_specs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            binary_dir = root / "npm/bin"
            binary_dir.mkdir(parents=True)
            executable = binary_dir / "server"
            executable.touch()
            manifest = root / "manifest.json"
            with patch.object(mcp, "MCP_MANIFEST", manifest), patch.object(mcp, "NPM_BIN_DIR", binary_dir):
                self.assertEqual(mcp.load_installed_servers(), [])
                manifest.write_text("{}")
                with self.assertRaisesRegex(RuntimeError, "must contain a list"):
                    mcp.load_installed_servers()
                manifest.write_text(json.dumps(["bad entry"]))
                with self.assertRaisesRegex(RuntimeError, "invalid entry"):
                    mcp.load_installed_servers()
                for record, message in (
                    ({"id": "BAD", "command": str(executable)}, "invalid server ID"),
                    ({"id": "local-memory", "command": str(executable)}, "duplicate or reserved"),
                    ({"id": "good", "command": str(executable), "args": "bad"}, "entry good is invalid"),
                    ({"id": "good", "command": "relative", "args": []}, "missing or outside"),
                ):
                    manifest.write_text(json.dumps([record]))
                    with self.subTest(record=record), self.assertRaisesRegex(RuntimeError, message):
                        mcp.load_installed_servers()
                manifest.write_text(json.dumps([{"id": "good", "command": str(executable), "args": ["--flag"], "package": "pkg@1"}]))
                loaded = mcp.load_installed_servers()
        self.assertEqual(loaded[0]["id"], "good")
        self.assertEqual(loaded[0]["server"]["args"], ["--flag"])
        self.assertEqual(loaded[0]["server"]["description"], "pkg@1")

    def test_installed_manifest_ignores_legacy_npm_playwright_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps([{
                "id": "npm-playwright-mcp",
                "package": "@playwright/mcp",
                "command": str(root / "removed" / "playwright-mcp"),
                "args": [],
            }]))
            with patch.object(mcp, "MCP_MANIFEST", manifest), patch.object(mcp, "NPM_BIN_DIR", root):
                self.assertEqual(mcp.load_installed_servers(), [])

    def test_configure_uses_vendored_playwright_and_respects_search_and_serena(self):
        installed = [
            {"id": "npm-playwright-mcp", "server": {"args": ["serve"], "transport": "stdio"}},
            {"id": "example", "server": {"args": ["run"], "transport": "stdio"}},
        ]
        with tempfile.TemporaryDirectory() as tmp, patch.object(mcp, "load_installed_servers", return_value=installed), \
             patch.object(mcp, "PYTHON_BIN_DIR", Path(tmp)), patch.dict(os.environ, {
                 "OPENHANDS_WEB_SEARCH_MCP_ENABLED": "false", "OPENHANDS_WORKSPACE_PATH": "/projects",
                 "OPENHANDS_MEMORY_MCP_API_KEY": "test-memory-key",
             }), \
             patch.object(mcp, "save_server") as save, patch.object(mcp, "save_optional_server") as optional, \
             patch.object(mcp, "persist_server") as persist, \
             patch.object(mcp, "set_enabled") as set_enabled, patch.object(mcp, "configure_stack_addons"), \
             patch.object(mcp, "configure_lazy_tools") as lazy_tools:
            mcp.configure()
        lazy_tools.assert_called_once_with()
        self.assertTrue(any(call.args[0] == "local-memory" for call in save.call_args_list))
        memory = next(call.args[1] for call in save.call_args_list if call.args[0] == "local-memory")
        self.assertEqual(memory["url"], "http://memory-mcp:8000/mcp")
        self.assertEqual(memory["auth"], {
            "strategy": "api_key",
            "value": "test-memory-key",
            "header_name": "X-API-Key",
        })
        self.assertIn("Vendored upstream MCP Memory Service", memory["description"])
        self.assertTrue(any(call.args[0] == "local-file-edit" for call in save.call_args_list))
        filesystem = next(call.args[1] for call in save.call_args_list
                         if call.args[0] == "local-filesystem")
        self.assertEqual(filesystem["command"], "node")
        self.assertEqual(filesystem["args"], ["/opt/agent-canvas/filesystem-mcp/dist/index.js", "--confine-roots", "/projects"])
        self.assertEqual(filesystem["transport"], "stdio")
        self.assertTrue(filesystem["enabled"])
        sequential_thinking = next(call.args[1] for call in save.call_args_list
                                   if call.args[0] == "sequential-thinking")
        self.assertEqual(sequential_thinking["command"], "node")
        self.assertEqual(sequential_thinking["args"], ["/opt/agent-canvas/sequential-thinking-mcp/dist/index.js"])
        self.assertEqual(sequential_thinking["env"]["DISABLE_THOUGHT_LOGGING"], "true")
        self.assertEqual(sequential_thinking["transport"], "stdio")
        self.assertTrue(sequential_thinking["enabled"])
        self.assertTrue(any(call.args[0] == "local-blender" for call in save.call_args_list))
        self.assertFalse(any(call.args[0] == "upstream-blender" for call in save.call_args_list))
        set_enabled.assert_any_call("upstream-blender", False)
        self.assertTrue(any(call.args[0] == "local-3mf-maker" for call in save.call_args_list))
        self.assertTrue(any(call.args[0] == "local-repo-context" for call in save.call_args_list))
        unity_mcp = next(call.args[1] for call in save.call_args_list
                         if call.args[0] == "unity-mcp")
        self.assertEqual(unity_mcp["url"], "http://unity-mcp:8080/mcp")
        self.assertEqual(unity_mcp["transport"], "streamable-http")
        self.assertEqual(unity_mcp["timeout"], 600000)
        unity_resources = next(call.args[1] for call in save.call_args_list
                               if call.args[0] == "unity-mcp-resources")
        self.assertEqual(unity_resources["command"], "/usr/local/bin/python")
        self.assertEqual(unity_resources["args"], ["/opt/agent-canvas/unity_mcp_resources.py"])
        self.assertEqual(unity_resources["transport"], "stdio")
        self.assertTrue(unity_resources["enabled"])
        self.assertTrue(any(call.args[0] == "context7" for call in optional.call_args_list))
        context7 = next(call.args[1] for call in optional.call_args_list if call.args[0] == "context7")
        self.assertEqual(context7["transport"], "stdio")
        self.assertEqual(context7["command"], "node")
        self.assertEqual(context7["args"][0], "/opt/agent-canvas/context7-mcp/server/dist/index.mjs")
        self.assertEqual(context7["env"]["OTEL_SDK_DISABLED"], "true")
        playwright = next(call.args[1] for call in save.call_args_list
                          if call.args[0] == "npm-playwright-mcp")
        self.assertEqual(playwright["command"], "node")
        self.assertEqual(playwright["args"], [
            "/opt/agent-canvas/playwright-mcp/cli.js", "--config",
            "/opt/agent-canvas/playwright-mcp.json", "--headless",
        ])
        self.assertEqual(playwright["transport"], "stdio")
        self.assertEqual(playwright["timeout"], 120000)
        set_enabled.assert_any_call("local-web-search", False)
        set_enabled.assert_any_call("serena", False)
        orca_disabled = next(
            call.args[1] for call in persist.call_args_list
            if call.args[0] == "local-orcaslicer"
        )
        self.assertFalse(orca_disabled["enabled"])
        self.assertFalse(any(call.args[0] == "npm-playwright-mcp" for call in optional.call_args_list))
        self.assertIn(["run"], [call.args[1]["args"] for call in optional.call_args_list])

    def test_configure_runs_with_search_and_serena_enabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            serena = root / "serena"
            serena.touch()
            with patch.object(mcp, "load_installed_servers", return_value=[]), \
                 patch.object(mcp, "PYTHON_BIN_DIR", root), patch.dict(os.environ, {
                     "OPENHANDS_WEB_SEARCH_MCP_ENABLED": "yes",
                     "OPENHANDS_MEMORY_MCP_API_KEY": "test-memory-key",
                 }), \
                 patch.object(mcp, "ensure_serena_python_project") as prepare, \
                 patch.object(mcp, "save_server") as save, patch.object(mcp, "save_optional_server") as optional, \
                 patch.object(mcp, "persist_server") as persist, \
                 patch.object(mcp, "set_enabled"), patch.object(mcp, "configure_stack_addons"), \
                 patch.object(mcp, "configure_lazy_tools"):
                mcp.configure()
        prepare.assert_called_once_with(serena)
        self.assertTrue(any(call.args[0] == "serena" for call in save.call_args_list))
        self.assertTrue(any(call.args[0] == "local-web-search" for call in optional.call_args_list))
        orca_disabled = next(
            call.args[1] for call in persist.call_args_list
            if call.args[0] == "local-orcaslicer"
        )
        self.assertFalse(orca_disabled["enabled"])

    def test_stack_addons_configures_available_local_servers_and_optional_remotes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("arxiv-mcp-server", "postgres-mcp"):
                (root / name).touch()
            arxiv_binary = root / "arxiv-mcp-server"
            mlflow_binary = root / "mlflow-mcp"
            mlflow_binary.touch()
            paperswithcode_python = root / "paperswithcode" / "bin" / "python"
            paperswithcode_python.parent.mkdir(parents=True)
            paperswithcode_python.touch()
            home = root / "home"
            with patch.object(mcp, "PYTHON_BIN_DIR", root), patch.object(mcp, "ARXIV_MCP_BIN", arxiv_binary), \
                 patch.object(mcp, "MLFLOW_MCP_BIN", mlflow_binary), \
                 patch.object(mcp, "PAPERSWITHCODE_MCP_PYTHON", paperswithcode_python), \
                 patch.object(mcp.Path, "home", return_value=home), \
                 patch.dict(os.environ, {"OPENHANDS_POSTGRES_URI": "postgresql://readonly", "OPENHANDS_GITHUB_TOKEN": "gh", "OPENHANDS_SENTRY_TOKEN": "sentry", "MLFLOW_TRACKING_URI": "sqlite:////tmp/mlflow-test.db"}), \
                 patch.object(mcp, "save_optional_server") as optional, patch.object(mcp, "persist_server") as persist:
                mcp.configure_stack_addons()
            self.assertTrue((home / ".openhands/mlflow").is_dir())
        self.assertEqual(optional.call_count, 6)
        self.assertEqual(persist.call_count, 0)
        mlflow = next(call.args[1] for call in optional.call_args_list if call.args[0] == "mlflow")
        self.assertEqual(mlflow["command"], str(mlflow_binary))
        self.assertEqual(mlflow["args"], [])
        self.assertEqual(mlflow["env"]["MLFLOW_TRACKING_URI"], "sqlite:////tmp/mlflow-test.db")
        self.assertIn("Vendored MLflow MCP", mlflow["description"])
        paperswithcode = next(call.args[1] for call in optional.call_args_list
                              if call.args[0] == "paperswithcode")
        self.assertEqual(paperswithcode["command"], str(paperswithcode_python))
        self.assertEqual(paperswithcode["args"], [str(mcp.PAPERSWITHCODE_MCP_ENTRY)])
        self.assertIn("Papers With Code MCP", paperswithcode["description"])
        arxiv = next(call.args[1] for call in optional.call_args_list if call.args[0] == "arxiv")
        self.assertEqual(arxiv["command"], str(arxiv_binary))
        self.assertEqual(arxiv["args"], ["--storage-path", "/home/openhands/.openhands/arxiv-papers"])
        self.assertIn("Vendored arXiv MCP", arxiv["description"])

    def test_mcp_stack_installs_the_vendored_project_into_the_registered_environment(self):
        root = Path(__file__).resolve().parents[2]
        stack = json.loads((root / "config/openhands-mcp-stack.json").read_text())
        projects = stack["python_projects"]
        self.assertEqual(projects, [
            {
                "project": "/opt/agent-canvas/third_party/arxiv-mcp-server/upstream",
                "environment": "/home/openhands/.local/python-tools/share/arxiv-mcp-server",
            },
            {
                "project": "/opt/agent-canvas/third_party/mlflow-mcp/upstream",
                "environment": "/home/openhands/.local/python-tools/share/mlflow-mcp",
            },
            {
                "project": "/opt/agent-canvas/third_party/mcp-paperswithcode/upstream",
                "environment": "/home/openhands/.local/python-tools/share/paperswithcode",
            },
        ])
        self.assertEqual(Path(projects[0]["environment"]) / "bin/arxiv-mcp-server", mcp.ARXIV_MCP_BIN)
        self.assertEqual(Path(projects[1]["environment"]) / "bin/mlflow-mcp", mcp.MLFLOW_MCP_BIN)
        self.assertEqual(Path(projects[2]["environment"]) / "bin/python", mcp.PAPERSWITHCODE_MCP_PYTHON)
        self.assertFalse(any(package.startswith("mlflow[") for package in stack["python"]))
        install_script = (root / "scripts/openhands/install-openhands-mcp-stack.sh").read_text()
        self.assertIn("uv sync --project", install_script)
        self.assertIn("--locked --no-dev", install_script)
        dockerfile = (root / "services/openhands/Dockerfile").read_text()
        self.assertIn("COPY third_party/mlflow-mcp/upstream/", dockerfile)
        self.assertIn("COPY third_party/arxiv-mcp-server/upstream/", dockerfile)
        self.assertIn("COPY third_party/mcp-paperswithcode/upstream/", dockerfile)
        for vendor_name in ("mlflow-mcp", "mcp-paperswithcode", "arxiv-mcp-server"):
            vendor_root = root / "services/openhands/third_party" / vendor_name
            entries = (vendor_root / "VENDOR_MANIFEST.sha256").read_text().splitlines()
            self.assertGreater(len(entries), 0)
            for entry in entries:
                expected, relative_path = parse_vendor_manifest_entry(entry)
                vendored_file = vendor_root / relative_path
                self.assertTrue(vendored_file.is_file(), relative_path)
                self.assertEqual(hashlib.sha256(vendored_file.read_bytes()).hexdigest(), expected, relative_path)

    def test_memory_service_vendor_manifest_and_compose_route(self):
        root = Path(__file__).resolve().parents[2]
        vendor_root = root / "services/openhands/third_party/mcp-memory-service"
        entries = (vendor_root / "VENDOR_MANIFEST.sha256").read_text().splitlines()
        self.assertGreater(len(entries), 0)
        for entry in entries:
            expected, relative_path = parse_vendor_manifest_entry(entry)
            vendored_file = vendor_root / relative_path
            self.assertTrue(vendored_file.is_file(), relative_path)
            self.assertEqual(hashlib.sha256(vendored_file.read_bytes()).hexdigest(), expected, relative_path)

        compose = (root / "compose.yaml").read_text()
        dockerfile = (vendor_root / "Dockerfile").read_text()
        self.assertIn("context: ./services/openhands/third_party/mcp-memory-service", compose)
        self.assertIn("MCP_MEMORY_STORAGE_BACKEND: sqlite_vec", compose)
        self.assertIn("MCP_EXTERNAL_EMBEDDING_URL: http://embedding-server:8081/v1/embeddings", compose)
        self.assertIn("memory-mcp-data:/data", compose)
        self.assertIn("uv sync --locked --no-dev", dockerfile)
        self.assertIn('"memory", "server", "--streamable-http"', dockerfile)
        self.assertFalse((root / "services/memory-mcp/app/mcp_server.py").exists())

    def test_sequential_thinking_vendor_is_built_and_hash_manifest_is_complete(self):
        root = Path(__file__).resolve().parents[2]
        vendor_root = root / "services/openhands/third_party/sequential-thinking"
        dockerfile = (root / "services/openhands/Dockerfile").read_text()
        self.assertIn("COPY third_party/sequential-thinking/upstream/ ./src/sequentialthinking/", dockerfile)
        self.assertIn("npm ci --ignore-scripts", dockerfile)
        self.assertIn("npm run build", dockerfile)
        self.assertIn("/opt/agent-canvas/sequential-thinking-mcp/dist/", dockerfile)
        workflow = (root / ".github/workflows/tests.yml").read_text()
        self.assertIn("Build vendored Sequential Thinking MCP", workflow)
        self.assertIn("OPENHANDS_SEQUENTIAL_THINKING_MCP_ENTRY", workflow)
        entries = (vendor_root / "VENDOR_MANIFEST.sha256").read_text().splitlines()
        self.assertGreater(len(entries), 0)
        for entry in entries:
            expected, relative_path = parse_vendor_manifest_entry(entry)
            vendored_file = vendor_root / relative_path
            self.assertTrue(vendored_file.is_file(), relative_path)
            self.assertEqual(hashlib.sha256(vendored_file.read_bytes()).hexdigest(), expected, relative_path)


    def test_stack_addons_disables_missing_credentials_and_binaries(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(mcp, "PYTHON_BIN_DIR", Path(tmp)), \
             patch.object(mcp, "ARXIV_MCP_BIN", Path(tmp) / "missing-arxiv-mcp-server"), \
             patch.object(mcp, "MLFLOW_MCP_BIN", Path(tmp) / "missing-mlflow-mcp"), \
             patch.object(mcp, "PAPERSWITHCODE_MCP_PYTHON", Path(tmp) / "missing-python"), \
             patch.dict(os.environ, {}, clear=True), patch.object(mcp, "save_optional_server") as optional, \
             patch.object(mcp, "persist_server") as persist:
            mcp.configure_stack_addons()
        optional.assert_not_called()
        self.assertEqual(persist.call_count, 6)

    def test_script_entrypoint_calls_configure_with_external_api_mocked(self):
        def fake_urlopen(request, timeout):
            if request.full_url.endswith("/api/settings"):
                response = {"agent_settings": {"mcp_config": {}}}
            elif request.full_url.endswith("/api/mcp/test"):
                response = {"ok": True, "tools": ["mock-tool"]}
            else:
                response = {}
            return BytesIO(json.dumps(response).encode())

        with patch.dict(os.environ, {
                 "SESSION_API_KEY": "test-key",
                 "OPENHANDS_MEMORY_MCP_API_KEY": "test-memory-key",
             }, clear=True), \
             patch.object(mcp.Path, "exists", return_value=False), patch.object(mcp.Path, "is_file", return_value=False), \
             patch.object(mcp.urllib.request, "urlopen", side_effect=fake_urlopen), \
             patch.object(sys, "argv", [str(mcp.__file__)]):
            runpy.run_path(str(mcp.__file__), run_name="__main__")


if __name__ == "__main__":
    unittest.main()
