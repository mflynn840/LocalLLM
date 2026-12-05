import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


BASE_URL = "http://127.0.0.1:18000"
SESSION_KEY_PATH = Path("/home/openhands/.openhands/agent-canvas/api-key.txt")
NPM_BIN_DIR = Path("/home/openhands/.local/npm/bin").resolve()
MCP_MANIFEST = Path("/home/openhands/.local/mcp-packages.json")
PYTHON_BIN_DIR = Path("/home/openhands/.local/python-tools/bin")


def ensure_serena_python_project(executable, project=Path("/projects")):
    """Enable semantic Python navigation when Serena inferred no languages."""
    import yaml
    config = project / ".serena/project.yml"
    if not config.exists():
        subprocess.run([str(executable), "project", "create", str(project), "--ls", "python"],
                       check=True, capture_output=True, timeout=30)
    base = yaml.safe_load(config.read_text()) or {}
    local = project / ".serena/project.local.yml"
    overrides = yaml.safe_load(local.read_text()) or {} if local.exists() else {}
    if not overrides.get("language_servers", base.get("language_servers")):
        overrides["language_servers"] = ["python"]
        local.write_text(yaml.safe_dump(overrides))
        print("Serena: enabled Python language server in local project overrides.")

class MCPUnavailable(RuntimeError):
    """The Canvas API responded, but the target MCP server is unavailable."""


def session_headers():
    session_key = os.environ.get("SESSION_API_KEY", "").strip()
    if not session_key and SESSION_KEY_PATH.is_file():
        session_key = SESSION_KEY_PATH.read_text(encoding="utf-8").strip()
    if not session_key:
        raise RuntimeError("OpenHands SESSION_API_KEY is unavailable for MCP configuration.")
    return {"X-Session-API-Key": session_key}


def request_json(path, *, method="GET", payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    request_headers = session_headers()
    if data is not None:
        request_headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=data,
        headers=request_headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=130) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(
            f"OpenHands API returned HTTP {error.code} for {method} {path}."
        ) from error


def current_servers():
    settings = request_json("/api/settings")
    return settings.get("agent_settings", {}).get("mcp_config", {})


def test_server(name, server, *, wait=False):
    test_spec = dict(server)
    test_spec["type"] = test_spec.pop("transport")
    attempts = 20 if wait else 1
    for attempt in range(attempts):
        result = request_json(
            "/api/mcp/test",
            method="POST",
            payload={"name": name, "server": test_spec, "timeout": min(120, server.get("timeout", 15))},
        )
        if result.get("ok"):
            return result.get("tools", [])
        if attempt + 1 < attempts:
            time.sleep(1)
    # Server error strings may contain credentials or endpoint URLs. Keep the
    # startup log safe; detailed diagnostics remain available in the Canvas UI.
    raise MCPUnavailable(f"Could not connect to MCP server {name}; inspect its Canvas MCP settings.")


def persist_server(name, server):
    encoded_name = urllib.parse.quote(name, safe="")
    existing = current_servers()
    method = "PATCH" if name in existing else "POST"
    request_json(
        f"/api/settings/mcp/{encoded_name}",
        method=method,
        payload=server,
    )

def save_server(name, server, *, wait=True):
    tools = test_server(name, server, wait=wait and server["transport"] != "stdio")
    persist_server(name, server)
    print(f"OpenHands MCP {name}: {', '.join(tools)}")


def set_enabled(name, enabled):
    if name not in current_servers():
        return
    request_json(
        f"/api/settings/mcp/{urllib.parse.quote(name, safe='')}",
        method="PATCH",
        payload={"enabled": enabled},
    )


def save_optional_server(name, server):
    """Disable an unavailable optional server without masking API failures."""
    try:
        save_server(name, server, wait=False)
    except MCPUnavailable as error:
        persist_server(name, {**server, "enabled": False})
        print(f"WARNING: {error} Disabled until the next configuration run.")


def configure_stack_addons():
    """Register every requested integration, including inactive credential slots."""
    python_servers = {
        "arxiv": ("arxiv-mcp-server", ["--storage-path", "/home/openhands/.openhands/arxiv-papers"],
                  "arXiv primary paper search, download and local paper reading"),
        "mlflow": ("mlflow", ["mcp", "run"], "Official MLflow MCP for experiment and trace inspection"),
        "postgres": ("postgres-mcp", ["--access-mode=restricted"],
                     "Postgres MCP Pro: read-only transactions; requires a read-only database role"),
    }
    for name, (binary, args, description) in python_servers.items():
        command = PYTHON_BIN_DIR / binary
        server = {"command": str(command), "args": args, "transport": "stdio",
                  "enabled": True, "description": description, "timeout": 120000}
        if name == "mlflow":
            # SQLite provides a durable local default without needing a separate
            # tracking service. An existing remote tracking URI takes precedence.
            server["env"] = {"MLFLOW_TRACKING_URI": os.environ.get("MLFLOW_TRACKING_URI") or
                             "sqlite:////home/openhands/.openhands/mlflow/tracking.db"}
            (Path.home() / ".openhands/mlflow").mkdir(parents=True, exist_ok=True)
        if name == "postgres":
            uri = os.environ.get("OPENHANDS_POSTGRES_URI", "").strip()
            server["env"] = {"DATABASE_URI": uri} if uri else {}
            if not uri:
                persist_server(name, {**server, "enabled": False})
                print("OpenHands MCP postgres: configured, disabled (OPENHANDS_POSTGRES_URI required).")
                continue
        if command.is_file():
            save_optional_server(name, server)
        else:
            persist_server(name, {**server, "enabled": False})
            print(f"OpenHands MCP {name}: configured, disabled (run scripts/openhands/install-openhands-mcp-stack.sh).")

    github_token = os.environ.get("OPENHANDS_GITHUB_TOKEN", "").strip()
    sentry_token = os.environ.get("OPENHANDS_SENTRY_TOKEN", "").strip()
    remote = {
        "github": {
            "url": "https://api.githubcopilot.com/mcp/",
            "headers": {**({"Authorization": f"Bearer {github_token}"} if github_token else {}),
                        "X-MCP-Toolsets": os.environ.get("OPENHANDS_GITHUB_TOOLSETS") or "repos,issues,pull_requests,actions"},
            "description": "Official GitHub MCP scoped to repos, issues, pull requests and Actions",
        },
        "sentry": {
            "url": "https://mcp.sentry.dev/mcp?skills=inspect",
            "headers": {"Authorization": f"Sentry-Bearer {sentry_token}"} if sentry_token else {},
            "description": "Official Sentry MCP scoped to error inspection",
        },
    }
    for name, server in remote.items():
        server.update(transport="streamable-http", enabled=True)
        if (github_token if name == "github" else sentry_token):
            save_optional_server(name, server)
        else:
            persist_server(name, {**server, "enabled": False})
            print(f"OpenHands MCP {name}: configured, disabled (credentials required).")


def load_installed_servers():
    if not MCP_MANIFEST.exists():
        return []
    records = json.loads(MCP_MANIFEST.read_text(encoding="utf-8"))
    if not isinstance(records, list):
        raise RuntimeError("OpenHands MCP package manifest must contain a list.")
    servers = []
    seen = set()
    for record in records:
        if not isinstance(record, dict):
            raise RuntimeError("OpenHands MCP package manifest contains an invalid entry.")
        name = record.get("id")
        command = record.get("command")
        args = record.get("args", [])
        if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", name):
            raise RuntimeError("OpenHands MCP package manifest contains an invalid server ID.")
        if name in seen or name in {"local-memory", "local-web-search", "local-file-edit", "local-repo-context", "ssh-hosts", "jetson-host"}:
            raise RuntimeError(f"OpenHands MCP package manifest contains duplicate or reserved server ID: {name}.")
        seen.add(name)
        if not isinstance(command, str) or not isinstance(args, list) or not all(
            isinstance(arg, str) for arg in args
        ):
            raise RuntimeError(f"OpenHands MCP package manifest entry {name} is invalid.")
        binary = Path(command)
        if not binary.is_absolute() or binary.parent != NPM_BIN_DIR or not binary.is_file():
            raise RuntimeError(f"Installed MCP executable for {name} is missing or outside the npm prefix.")
        servers.append(
            {
                "id": name,
                "server": {
                    "command": str(binary),
                    "args": args,
                    "transport": "stdio",
                    "enabled": True,
                    "description": str(record.get("package", name)),
                },
            }
        )
    return servers


def configure():
    # Validate the whole installed-server manifest before changing settings.
    installed_servers = load_installed_servers()
    save_server(
        "local-memory",
        {
            "url": "http://memory-mcp:8000/mcp",
            "transport": "streamable-http",
            "enabled": True,
            "description": "Shared local persistent project memory",
        },
    )

    search_enabled = os.environ.get("OPENHANDS_WEB_SEARCH_MCP_ENABLED", "true").lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    if search_enabled:
        save_optional_server(
            "local-web-search",
            {
                "url": "http://web-search-mcp:8000/mcp",
                "transport": "streamable-http",
                "enabled": True,
                "description": "Local SearXNG search and guarded page fetching",
            },
        )
    else:
        set_enabled("local-web-search", False)
        print("OpenHands web-search MCP is disabled.")

    save_server(
        "local-file-edit",
        {
            "url": "http://file-edit-mcp:8000/mcp",
            "transport": "streamable-http",
            "enabled": True,
            "description": "Line-based file editing with revision checks and diffs",
        },
    )

    save_server(
        "local-repo-context",
        {
            "url": "http://repo-context-mcp:8000/mcp",
            "transport": "streamable-http",
            "enabled": True,
            "description": "Live repository evidence, dependency declarations, and check receipts",
        },
    )

    # Context7's official HTTP MCP endpoint supplies version-specific library
    # docs. Queries contain package names and questions only; do not send source.
    save_server(
        "context7",
        {
            "url": "https://mcp.context7.com/mcp",
            "transport": "streamable-http",
            "enabled": True,
            "description": "Current version-specific library documentation; send API questions, never local source",
        },
    )

    save_server(
        "ssh-hosts",
        {
            "command": "/usr/local/bin/python",
            "args": ["/opt/agent-canvas/ssh-mcp.py"],
            "transport": "stdio",
            "enabled": True,
            "description": "Manage named SSH hosts and run remote commands and file transfers through the WSL host; SSH keys stay on the host",
        },
    )
    serena = PYTHON_BIN_DIR / "serena"
    if serena.is_file():
        ensure_serena_python_project(serena)
        save_server(
            "serena",
            {
                "command": str(serena),
                "args": ["start-mcp-server", "--context=ide", "--project=/projects"],
                "env": {"UV_TOOL_DIR": "/home/openhands/.local/python-tools/share/uv/tools",
                        "SERENA_HOME": "/home/openhands/.openhands/serena"},
                "transport": "stdio",
                "enabled": True,
                "description": "Project-scoped LSP semantic navigation and symbol refactoring",
                # FastMCP server-definition timeouts are milliseconds.
                "timeout": 180000,
            },
        )
    else:
        set_enabled("serena", False)
        print("Serena MCP is unavailable until serena-agent is installed in the Python tool prefix.")
    set_enabled("jetson-host", False)
    configure_stack_addons()

    for record in installed_servers:
        server = dict(record["server"])
        if record["id"] == "npm-playwright-mcp":
            server["args"] = [*server.get("args", []), "--config",
                              "/opt/agent-canvas/playwright-mcp.json", "--headless"]
        save_optional_server(record["id"], server)


if __name__ == "__main__":
    configure()
