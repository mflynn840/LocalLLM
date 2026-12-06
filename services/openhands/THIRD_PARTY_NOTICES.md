---
noteId: "091579a0f1ab11f1945c0fdb2f7dd66f"
tags: []

---

# Third-party notices

## MCP for Blender

The complete 98-file tracked source tree from [ahujasid/mcp-for-blender](https://github.com/ahujasid/mcp-for-blender), version 2.5.0 at commit `69efd711b98d028424098e6deeb77f0327e2dcd6`, is vendored unmodified in `third_party/mcp-for-blender/upstream/`. `VENDOR_MANIFEST.sha256` records each copied file. The original README, addon, MCP server, bundled addon, all Python modules, guides, assets, integrations, install scripts, tests, lockfile and licenses are retained. The upstream project is GPL-3.0-or-later; its `LICENSE` and `LICENSE-MIT` are retained with the source.

OpenHands registers and launches the upstream MCP server in a separate Python environment (MCP SDK 1.x), with the bundled Blender addon in a private Xvfb display. This makes the upstream live-scene tool set available alongside the workspace-scoped `local-blender` tools. The complete source, including its asset and optional paid-provider integrations, is present and available; provider tools still require their documented network access and any required user API credentials. `DISABLE_TELEMETRY=true` and `BLENDERMCP_NO_UPDATE_CHECK=1` disable telemetry and addon update checks in the OpenHands-launched instance. The adapter, isolated-render MCP, and launcher are local project changes; the upstream tree itself is not patched.

## Context7 MCP

The Context7 MCP package source is copied from [upstash/context7](https://github.com/upstash/context7/tree/1a77754d9e40ecf82849bd55bd5917dc2116cf1c/packages/mcp), commit `1a77754d9e40ecf82849bd55bd5917dc2116cf1c`, and retained in `third_party/context7-mcp/` under its MIT license. The OpenHands image bundles that package's upstream MCPB build and starts it as a local stdio MCP server. Context7's documentation API, parsing, and crawling services remain hosted by Upstash; tool queries leave this host. `OTEL_SDK_DISABLED=true` disables the MCP package's telemetry.

## Lazy Tool

The Go source for [mcp-shark/lazy-tool](https://github.com/mcp-shark/lazy-tool/tree/06cc200e85dd916dff7c0d789b7f0fca56192ab3), commit `06cc200e85dd916dff7c0d789b7f0fca56192ab3`, is copied into `third_party/lazy-tool/` under its MIT license. The OpenHands image runs the locally built stdio MCP server and stores its SQLite and vector catalog in the persistent OpenHands state volume. The catalog indexes local memory, file editing, repository context, and Context7 tool schemas. Calls proxied to Context7 still send their documentation query to Upstash.

## Official Filesystem MCP

The complete filesystem package source, tests, README, changelog and license
are copied from
[modelcontextprotocol/servers](https://github.com/modelcontextprotocol/servers/tree/e849e7cd19678b358ec1cd0465a74e122b6443c1/src/filesystem),
commit `e849e7cd19678b358ec1cd0465a74e122b6443c1`, package version 2.4.2. It is retained in
`third_party/filesystem-mcp/upstream/`; the copied package license records the
upstream project's Apache-2.0 transition and the original MIT terms that still
apply to contributions that have not been relicensed. The documentation keeps
its upstream CC-BY-4.0 terms. The server runs as a local stdio process in
OpenHands and receives only the configured workspace directory as its allowed
path. `VENDOR_MANIFEST.sha256` records the copied upstream package files.

## MCP for Unity

The complete upstream source tree from [CoplayDev/unity-mcp](https://github.com/CoplayDev/unity-mcp), release `v10.3.0`, commit `aa5fc638d623f56178d50329d9ad8c541a57fe66`, is vendored unmodified in `third_party/unity-mcp/upstream/` under the MIT license. It includes the Unity Editor package, Python MCP server, upstream skill, documentation, and license files.

The `unity-mcp` Compose service builds the vendored Python server and exposes its HTTP MCP endpoint to OpenHands over the local Compose network. The `unity-mcp-proxy` publishes HTTP and WebSocket traffic only on host loopback port 18100. The upstream Unity skill is copied into `config/openhands-skills/unity-mcp-orchestrator/` for OpenHands' read-only skill mount. `DISABLE_TELEMETRY=1`, `UNITY_MCP_DISABLE_TELEMETRY=1`, and `MCP_DISABLE_TELEMETRY=1` disable upstream telemetry.

## MLflow MCP

The complete tracked source tree from [kkruglik/mlflow-mcp](https://github.com/kkruglik/mlflow-mcp/tree/ee7681417bbc7fc9036085bc122266f98d00f8e0), release `v0.4.1`, is vendored in `third_party/mlflow-mcp/upstream/` under its MIT license. `VENDOR_MANIFEST.sha256` records the copied files. The upstream lockfile is retained and used to install the project into an isolated persistent environment. OpenHands registers its stdio server under the existing `mlflow` ID and uses `MLFLOW_TRACKING_URI` (default: local SQLite storage).
