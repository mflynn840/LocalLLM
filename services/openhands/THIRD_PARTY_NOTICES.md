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

## Official Sequential Thinking MCP

The complete Sequential Thinking package source, tests, README, changelog and
license are copied from
[modelcontextprotocol/servers](https://github.com/modelcontextprotocol/servers/tree/e849e7cd19678b358ec1cd0465a74e122b6443c1/src/sequentialthinking),
commit `e849e7cd19678b358ec1cd0465a74e122b6443c1`, package version 2.2.1. It
is retained in `third_party/sequential-thinking/upstream/` under the upstream
project's MIT/Apache-2.0 transition terms; the license file and package
documentation are preserved, including the documentation's CC-BY-4.0 terms.
OpenHands builds and runs it as a local stdio MCP server and disables thought
logging to stderr. `VENDOR_MANIFEST.sha256` records the copied upstream package
files.

## MCP for Unity

The complete upstream source tree from [CoplayDev/unity-mcp](https://github.com/CoplayDev/unity-mcp), release `v10.3.0`, commit `aa5fc638d623f56178d50329d9ad8c541a57fe66`, is vendored unmodified in `third_party/unity-mcp/upstream/` under the MIT license. It includes the Unity Editor package, Python MCP server, upstream skill, documentation, and license files.

The `unity-mcp` Compose service builds the vendored Python server and exposes its HTTP MCP endpoint to OpenHands over the local Compose network. The `unity-mcp-proxy` publishes HTTP and WebSocket traffic only on host loopback port 18100. The upstream Unity skill is copied into `config/openhands-skills/unity-mcp-orchestrator/` for OpenHands' read-only skill mount. `DISABLE_TELEMETRY=1`, `UNITY_MCP_DISABLE_TELEMETRY=1`, and `MCP_DISABLE_TELEMETRY=1` disable upstream telemetry.

## MLflow MCP

The complete tracked source tree from [kkruglik/mlflow-mcp](https://github.com/kkruglik/mlflow-mcp/tree/ee7681417bbc7fc9036085bc122266f98d00f8e0), release `v0.4.1`, is vendored in `third_party/mlflow-mcp/upstream/` under its MIT license. `VENDOR_MANIFEST.sha256` records the copied files. The upstream lockfile is retained and used to install the project into an isolated persistent environment. OpenHands registers its stdio server under the existing `mlflow` ID and uses `MLFLOW_TRACKING_URI` (default: local SQLite storage).

## arXiv MCP Server

The complete tracked source tree from [blazickjp/arxiv-mcp-server](https://github.com/blazickjp/arxiv-mcp-server/tree/aeb82ecf0e3d6e44d6d1b0341aaef35be5d19df1), release `0.8.2`, is vendored in `third_party/arxiv-mcp-server/upstream/` under the Apache-2.0 license. `VENDOR_MANIFEST.sha256` records the copied files. OpenHands installs it from the retained `uv.lock` into an isolated persistent environment and registers its stdio server as `arxiv`. Paper storage is local to the OpenHands state volume; searches, paper downloads, citation graphs, and source retrieval use upstream arXiv or Semantic Scholar services as needed.

## Papers With Code MCP

The complete tracked source tree from [hbg/mcp-paperswithcode](https://github.com/hbg/mcp-paperswithcode/tree/4ea2305145f63678884b55151e5b763a6377151d), commit `4ea2305145f63678884b55151e5b763a6377151d`, is vendored in `third_party/mcp-paperswithcode/upstream/` under its MIT license. `VENDOR_MANIFEST.sha256` records the copied files. The dependency constraint, direct `httpx` dependency, and FastMCP import in `pyproject.toml` and `src/mcp_paperswithcode/server.py` are locally patched to use MCP SDK 2.x, which supports OpenHands' discovery handshake. OpenHands installs it into an isolated persistent Python environment and registers its stdio server as `paperswithcode`. Its search and metadata tools query the Papers With Code API; the `read_paper_from_url` tool fetches the URL supplied by the agent.
