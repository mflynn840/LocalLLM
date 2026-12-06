---
noteId: "97e0f213edf811f18cc4bf548aaf502a"
tags: []

---

# Third-party notices and provider provenance

The complete upstream Blender MCP 2.5.0 source (98 tracked files, commit
`69efd711b98d028424098e6deeb77f0327e2dcd6`) is retained under
`services/openhands/third_party/mcp-for-blender/upstream/` and used as an
OpenHands MCP integration. Its GPL-3.0-or-later and MIT license files remain
beside the source. A SHA-256 manifest verifies the copied tree. OpenHands
launches its live-scene tools in a private Xvfb display and disables telemetry
and update checks. Optional asset and paid-provider capabilities retain the
upstream requirements for network access and any required user credentials.

The bundled `writing-good-tests.md` reference comes from
[Superpowers at 22f0b463](https://github.com/obra/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7/skills/test-driven-development).
It is MIT-licensed; the notice is in `third_party/superpowers/LICENSE` and beside
the bundled reference.

The OrcaSlicer MCP connector and its OrcaSlicer agent skill are copied from
[MaxEllis/orcaslicer-mcp at 35c6a086](https://github.com/MaxEllis/orcaslicer-mcp/tree/35c6a086e1334c0f7b0b408ab4d13249c904d67e).
They are licensed under AGPL-3.0-only; the upstream license is retained at
`services/openhands/orcaslicer_mcp/LICENSE`. The vendored source lives in
`services/openhands/orcaslicer_mcp/`, and the skill is in
`config/openhands-skills/orcaslicer-mcp/`. Upstream version: 0.1.29.
The vendored package reports that source version when run from the OpenHands
image without installing a wheel.

The unmodified Microsoft Playwright MCP 0.0.86 checkout at commit
`1c3292069e5e04b6f206734eaa64464c6fc10cea` is vendored under
`services/openhands/third_party/playwright-mcp/upstream/` with its Apache-2.0
license. The OpenHands image installs production dependencies from the
upstream lockfile with lifecycle scripts disabled and launches the vendored
stdio server. Isolated browser contexts use the requested pages without
sharing a persistent browser profile.

Observed installations on 2026-12-01:

| Component | Installed version | License / upstream | Execution and data boundary |
| --- | --- | --- | --- |
| OpenHands SDK/tools | 1.63.1 | [MIT](https://github.com/OpenHands/software-agent-sdk/blob/main/LICENSE) | Native host user or Canvas container; executes tools with that user's permissions. |
| MCP Python SDK | 2.3.0 native/Canvas | MIT; modelcontextprotocol/python-sdk | Local file-edit service intentionally uses its separate MCP 1.x dependency range. |
| FastMCP | 4.2.6 native; 4.2.3 Canvas | Apache-2.0; PrefectHQ/fastmcp | Existing SDK transport layer; lifecycle tested in both environments. |
| Serena application | 2.1.0 | [GPL-3.0-or-later](https://github.com/oraios/serena/blob/main/LICENSE) | Project files and language-server analysis in a separate process. SolidLSP is separately MIT-licensed; Serena v2 is not wholly MIT. |
| Pyright | 1.1.403 selected by Serena | MIT; microsoft/pyright | Installed by Serena's pinned UV invocation; analyzes project files locally. |
| Playwright MCP | 0.0.86, commit `1c329206` | [Apache-2.0](https://github.com/microsoft/playwright-mcp/blob/1c3292069e5e04b6f206734eaa64464c6fc10cea/LICENSE) | Vendored CLI and lockfile; browser sees requested pages. Isolated contexts avoid shared profiles. |
| Browser MCP | 2.5.0 | Apache-2.0; BrowserMCP/mcp | Requires an externally paired browser extension; not needed by headless acceptance. |
| Context7 | Vendored MCP client v4.9.6, upstream commit `1a77754d9e40ecf82849bd55bd5917dc2116cf1c` | [MIT](https://github.com/upstash/context7/blob/1a77754d9e40ecf82849bd55bd5917dc2116cf1c/packages/mcp/LICENSE); upstash/context7 | Local stdio process; documentation API, parsing, and crawling remain hosted. Queries leave the host. Send package/API questions, not source, credentials or personal data. MCP telemetry is disabled. |
| Lazy Tool | Vendored source at upstream commit `06cc200e85dd916dff7c0d789b7f0fca56192ab3` | [MIT](https://github.com/mcp-shark/lazy-tool/blob/06cc200e85dd916dff7c0d789b7f0fca56192ab3/LICENSE); mcp-shark/lazy-tool | Local Go MCP process with persistent SQLite/vector catalog; indexes local memory, file editing, repository context, and Context7 tool schemas. Invoked Context7 queries still reach Upstash. |
| Filesystem MCP | Vendored package v2.4.2, upstream commit `e849e7cd19678b358ec1cd0465a74e122b6443c1` | [modelcontextprotocol/servers](https://github.com/modelcontextprotocol/servers/tree/e849e7cd19678b358ec1cd0465a74e122b6443c1/src/filesystem); applicable upstream code licenses and documentation terms are retained in the package `LICENSE` and README | Local stdio process, restricted to `OPENHANDS_WORKSPACE_PATH` (default `/projects`); file operations stay within that allow-list. |
| SearXNG | Running image snapshot | AGPL-3.0-or-later; searxng/searxng | Search terms reach configured public engines; pages are untrusted input. |

`config/openhands-native-requirements.lock` pins all 180 distributions observed
in the verified native Python 3.13 environment. `scripts/openhands/audit-openhands-runtime.py`
exports their installed versions, declared licenses and upstream URLs without
credentials. The npm/provider snapshot and image build evidence are in
`runtime/phase7/`. Existing mutable service image tags, ranged requirements,
OS packages and hosted services prevent a claim of a completely reproducible
or vulnerability-audited installation. This inventory is not such an audit.

The registration executable allowlist prevents arbitrary npm manifest commands.
Npm lifecycle scripts remain disabled by default. Credentials belong in private
configuration/environment values. Optional providers are isolated and disabled
when unavailable; credential-based providers are only usable after their
required configuration is supplied. Add-on integrations changed concurrently
with this pass need their own version/credential acceptance before broader use.
