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
ARXIV_MCP_BIN = Path("/home/openhands/.local/python-tools/share/arxiv-mcp-server/bin/arxiv-mcp-server")
MLFLOW_MCP_BIN = Path("/home/openhands/.local/python-tools/share/mlflow-mcp/bin/mlflow-mcp")
PAPERSWITHCODE_MCP_PYTHON = Path("/home/openhands/.local/python-tools/share/paperswithcode/bin/python")
PAPERSWITHCODE_MCP_ENTRY = Path(
    "/opt/agent-canvas/third_party/mcp-paperswithcode/upstream/src/mcp_paperswithcode/server.py"
)
LAZY_TOOL_BIN = Path("/usr/local/bin/lazy-tool")
LAZY_TOOL_CONFIG = Path("/opt/agent-canvas/lazy-tool.yaml")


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


def configure_lazy_tools():
    """Index configured MCP sources, then expose Lazy Tool as an optional MCP."""
    memory_api_key = os.environ.get("OPENHANDS_MEMORY_MCP_API_KEY", "").strip()
    # MCP settings encrypt environment values at rest. A config path is not a
    # secret, but OpenHands does not know that and hands the encrypted value to
    # stdio children unchanged. Keep the path in argv and reserve env for the
    # actual credential.
    lazy_tool_args = ["--config", str(LAZY_TOOL_CONFIG), "serve"]
    lazy_tool_env = {}
    if memory_api_key:
        lazy_tool_env["OPENHANDS_MEMORY_MCP_API_KEY"] = memory_api_key
    server = {
        "command": str(LAZY_TOOL_BIN),
        "args": lazy_tool_args,
        "env": lazy_tool_env,
        "transport": "stdio",
        "enabled": True,
        "description": (
            "On-demand MCP catalog: search configured local MCP capabilities, inspect their schemas, "
            "and invoke the exact upstream capability"
        ),
        "timeout": 120000,
    }
    if not LAZY_TOOL_BIN.is_file() or not LAZY_TOOL_CONFIG.is_file():
        persist_server("lazy-tools", {**server, "enabled": False})
        print("WARNING: Lazy Tool binary or config is missing; MCP disabled.")
        return
    if not memory_api_key:
        persist_server("lazy-tools", {**server, "enabled": False})
        print("WARNING: Memory MCP credential is missing; Lazy Tool MCP disabled.")
        return

    env = os.environ.copy()
    try:
        subprocess.run(
            [str(LAZY_TOOL_BIN), "--config", str(LAZY_TOOL_CONFIG), "reindex"],
            check=True,
            capture_output=True,
            text=True,
            timeout=300,
            env=env,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as error:
        persist_server("lazy-tools", {**server, "enabled": False})
        print(f"WARNING: Lazy Tool indexing failed ({type(error).__name__}); MCP disabled.")
        return

    save_optional_server("lazy-tools", server)
    print("Lazy Tool catalog refreshed from configured MCP sources.")


def configure_stack_addons():
    """Register every requested integration, including inactive credential slots."""
    python_servers = {
        "arxiv": (ARXIV_MCP_BIN, ["--storage-path", "/home/openhands/.openhands/arxiv-papers"],
                  "Vendored arXiv MCP for paper search, bounded local reading, original LaTeX, citations, and topic watches"),
        "mlflow": (MLFLOW_MCP_BIN, [],
                   "Vendored MLflow MCP for experiment tracking, run comparison, artifact access, and model registry"),
        "paperswithcode": (PAPERSWITHCODE_MCP_PYTHON, [str(PAPERSWITHCODE_MCP_ENTRY)],
                           "Vendored Papers With Code MCP for paper search, research areas, authors, datasets, methods, results, and code repositories"),
        "postgres": (PYTHON_BIN_DIR / "postgres-mcp", ["--access-mode=restricted"],
                     "Postgres MCP Pro: read-only transactions; requires a read-only database role"),
    }
    for name, (command, args, description) in python_servers.items():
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
        if name == "npm-playwright-mcp":
            # This legacy npm record is superseded by the source vendored into
            # the OpenHands image; do not require its old global executable.
            continue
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
            "auth": {
                "strategy": "api_key",
                "value": os.environ["OPENHANDS_MEMORY_MCP_API_KEY"],
                "header_name": "X-API-Key",
            },
            "description": "Vendored upstream MCP Memory Service for persistent, semantically searchable memory",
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
            "description": "Workspace file editing with revision checks, diffs, and image viewing for vision-capable agents",
        },
    )

    # Vendor the official filesystem MCP. local_execution.py replaces this
    # initial root with the exact workspace selected for each conversation;
    # the server's own path checks enforce that per-conversation boundary.
    save_server(
        "local-filesystem",
        {
            "command": "node",
            "args": [
                "/opt/agent-canvas/filesystem-mcp/dist/index.js",
                "--confine-roots",
                os.environ.get("OPENHANDS_WORKSPACE_PATH", "/projects"),
            ],
            "transport": "stdio",
            "enabled": True,
            "description": "Vendored official MCP filesystem tools, restricted to the selected OpenHands workspace",
            "timeout": 120000,
        },
    )

    save_server(
        "sequential-thinking",
        {
            "command": "node",
            "args": ["/opt/agent-canvas/sequential-thinking-mcp/dist/index.js"],
            "env": {"DISABLE_THOUGHT_LOGGING": "true"},
            "transport": "stdio",
            "enabled": True,
            "description": (
                "Vendored official Sequential Thinking MCP for structured multi-step analysis, "
                "planning, revision, and branching"
            ),
            "timeout": 120000,
        },
    )

    # Run the copied upstream Context7 MCP source locally over stdio. The MCP
    # process still queries Context7's hosted documentation API; keep telemetry
    # disabled and send package/API questions, never local source.
    save_optional_server(
        "context7",
        {
            "command": "node",
            "args": [
                "/opt/agent-canvas/context7-mcp/server/dist/index.mjs",
                "--transport",
                "stdio",
            ],
            "env": {"OTEL_SDK_DISABLED": "true"},
            "transport": "stdio",
            "enabled": True,
            "description": "Vendored upstream Context7 MCP server for current version-specific library docs; sends package/API questions to Context7, never local source",
            "timeout": 120000,
        },
    )

    # Use one workspace-scoped Blender MCP. It runs the pinned Blender binary
    # on demand and avoids a second persistent upstream Blender process per
    # conversation. Keep the legacy server disabled if it exists in settings.
    for name, script, description, timeout in (
        ("local-blender", "/opt/agent-canvas/blender_mcp.py",
         "The single Blender MCP: edit workspace .blend files, inspect scene structure, render multi-angle PNG image content, and iterate visually",
         1_800_000),
        ("local-3mf-maker", "/opt/agent-canvas/three_mf_mcp.py",
         "Create, inspect, and validate multi-part millimeter 3MF packages with materials and transforms for Orca Slicer",
         120_000),
        ("local-orcaslicer", "/opt/agent-canvas/orcaslicer_mcp_launcher.py",
         "Control a running OrcaSlicer through its authenticated Remote API: settings, presets, models, slicing, projects, plates, and printer status",
         300_000),
    ):
        server = {
            "command": "/usr/local/bin/python",
            "args": [script],
            "transport": "stdio",
            "description": description,
            "timeout": timeout,
        }
        if name == "local-orcaslicer":
            orca_url = os.environ.get("ORCA_API_URL", "").strip()
            orca_token = os.environ.get("ORCA_API_TOKEN", "").strip()
            if not orca_url or not orca_token:
                persist_server(name, {**server, "enabled": False})
                print("OpenHands MCP local-orcaslicer: disabled (ORCA_API_URL and ORCA_API_TOKEN are required).")
                continue
            # The stdio MCP inherits the OpenHands container environment. Keep
            # tokens out of the persisted Canvas MCP settings document.
            server["enabled"] = True
            save_optional_server(name, server)
        else:
            server["enabled"] = True
            save_server(name, server)

    set_enabled("upstream-blender", False)

    save_server(
        "local-repo-context",
        {
            "url": "http://repo-context-mcp:8000/mcp",
            "transport": "streamable-http",
            "enabled": True,
            "description": "Live repository evidence, dependency declarations, and check receipts",
        },
    )

    # Populate the persisted catalog only after its source MCP servers have
    # started and been registered. The search MCP stays optional if indexing
    # or its stdio handshake fails.
    configure_lazy_tools()

    save_server(
        "unity-mcp",
        {
            "url": "http://unity-mcp:8080/mcp",
            "transport": "streamable-http",
            "enabled": True,
            "description": (
                "Vendored MCP for Unity Editor automation; connect the Unity Editor to "
                "http://127.0.0.1:18100 in Window > MCP for Unity"
            ),
            "timeout": 600000,
        },
    )

    # OpenHands surfaces MCP tools but does not currently expose the MCP
    # resources/read protocol to agents. This local stdio adapter exposes those
    # resources plus bounded, one-call Unity test helpers without changing the
    # vendored server.
    save_server(
        "unity-mcp-resources",
        {
            "command": "/usr/local/bin/python",
            "args": ["/opt/agent-canvas/unity_mcp_resources.py"],
            "transport": "stdio",
            "enabled": True,
            "description": (
                "Unity MCP resources and bounded testing helpers: list/read mcpforunity:// resources, "
                "inspect_unity_test_capabilities, and run_unity_tests for one filtered Test Framework run"
            ),
            "timeout": 120000,
        },
    )

    save_server(
        "game-assets-mcp",
        {
            "url": "http://game-assets-mcp:8000/mcp",
            "transport": "streamable-http",
            "enabled": True,
            "description": (
                "Shared Unity/Unreal asset vault: source discovery, explicit public downloads, exact license provenance, "
                "Qdrant semantic search, local manifest, and VLM-captioned previews"
            ),
            "timeout": 300000,
        },
    )

    # Unreal Engine 5.9+ ships Epic's official (Experimental) editor MCP.
    # It binds to loopback without authentication, so only register it when an
    # explicit trusted bridge is configured and reachable from this container.
    unreal_url = os.environ.get(
        "OPENHANDS_UNREAL_MCP_URL", "http://host.docker.internal:8000/mcp"
    ).strip()
    unreal_enabled = os.environ.get("OPENHANDS_UNREAL_MCP_ENABLED", "false").lower() in {
        "1", "true", "yes", "on",
    }
    unreal_server = {
        "url": unreal_url,
        "transport": "streamable-http",
        "enabled": unreal_enabled,
        "description": (
            "Epic's built-in Unreal Engine MCP (Experimental); editor and project automation. "
            "Calls run on the editor game thread. Keep the unauthenticated listener private and local."
        ),
        "timeout": int(os.environ.get("OPENHANDS_UNREAL_MCP_TIMEOUT", "600000")),
    }
    if unreal_enabled:
        save_optional_server("unreal-mcp", unreal_server)
    else:
        persist_server("unreal-mcp", unreal_server)
        print("OpenHands MCP unreal-mcp: disabled until a trusted local editor bridge is configured.")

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

    # Use the pinned upstream checkout bundled into the OpenHands image. Keep
    # the existing server ID so saved settings and browser skill filtering
    # remain compatible with already configured OpenHands instances.
    save_server(
        "npm-playwright-mcp",
        {
            "command": "node",
            "args": [
                "/opt/agent-canvas/playwright-mcp/cli.js",
                "--config",
                "/opt/agent-canvas/playwright-mcp.json",
                "--headless",
            ],
            "transport": "stdio",
            "enabled": True,
            "description": "Vendored Microsoft Playwright MCP 0.0.86 for isolated headless browser navigation and interaction",
            "timeout": 120000,
        },
    )

    for record in installed_servers:
        # Playwright MCP is vendored and launched from the image; ignore any
        # legacy npm manifest entry left by a previous installation.
        if record["id"] == "npm-playwright-mcp":
            continue
        server = dict(record["server"])
        save_optional_server(record["id"], server)


if __name__ == "__main__":
    configure()
