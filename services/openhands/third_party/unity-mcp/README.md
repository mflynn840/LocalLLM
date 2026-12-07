# MCP for Unity integration

Vendored from CoplayDev/unity-mcp `v10.3.0` at commit
`aa5fc638d623f56178d50329d9ad8c541a57fe66`. The upstream source and MIT license are in
`upstream/`.

## OpenHands server

Compose builds `upstream/Server` with its upstream Dockerfile and runs the MCP server over
HTTP. OpenHands reaches it at `http://unity-mcp:8080/mcp`; Unity Editor reaches the same
server through `http://127.0.0.1:18100`. The published host port is loopback-only and can be
changed with `OPENHANDS_UNITY_MCP_PORT`. Telemetry is disabled in the container.

Start or refresh the integration with:

```bash
docker compose --profile openhands up -d unity-mcp openhands
```

## Unity project setup

Add the vendored UPM package in a Unity project's `Packages/manifest.json`. The path is
relative to the `Packages/` directory; for a project directly under this repository's
`runtime/` directory, it is:

```json
"com.coplaydev.unity-mcp": "file:../../../services/openhands/third_party/unity-mcp/upstream/MCPForUnity"
```

In Unity, open **Window > MCP for Unity**, select **HTTP Local**, set the URL to
`http://127.0.0.1:18100`, and connect. Then ask OpenHands to perform a small Unity task; the
`unity-mcp-orchestrator` skill in `config/openhands-skills/` describes the resource-first
workflow.

The repository currently has no Unity project, so this integration does not add the package
to any existing project automatically.

## OpenHands resource access

OpenHands also registers a local stdio adapter with `list_unity_resources` and
`read_unity_resource(uri)`. It exposes `inspect_unity_test_capabilities` for a compact live test
tool inventory and `run_unity_tests` for one filtered Unity Test Framework job with a bounded wait
and compact result summary. The adapter makes Unity's resource-first workflow available without
changing the vendored server. Unity tasks select both the upstream `unity-mcp` tools and this
adapter.
