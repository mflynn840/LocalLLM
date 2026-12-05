---
noteId: "97e0f213edf811f18cc4bf548aaf502a"
tags: []

---

# Third-party notices and provider provenance

The bundled `writing-good-tests.md` reference comes from
[Superpowers at 22f0b463](https://github.com/obra/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7/skills/test-driven-development).
It is MIT-licensed; the notice is in `third_party/superpowers/LICENSE` and beside
the bundled reference.

Observed installations on 2026-12-01:

| Component | Installed version | License / upstream | Execution and data boundary |
| --- | --- | --- | --- |
| OpenHands SDK/tools | 1.63.1 | [MIT](https://github.com/OpenHands/software-agent-sdk/blob/main/LICENSE) | Native host user or Canvas container; executes tools with that user's permissions. |
| MCP Python SDK | 2.3.0 native/Canvas | MIT; modelcontextprotocol/python-sdk | Local file-edit service intentionally uses its separate MCP 1.x dependency range. |
| FastMCP | 4.2.6 native; 4.2.3 Canvas | Apache-2.0; PrefectHQ/fastmcp | Existing SDK transport layer; lifecycle tested in both environments. |
| Serena application | 2.1.0 | [GPL-3.0-or-later](https://github.com/oraios/serena/blob/main/LICENSE) | Project files and language-server analysis in a separate process. SolidLSP is separately MIT-licensed; Serena v2 is not wholly MIT. |
| Pyright | 1.1.403 selected by Serena | MIT; microsoft/pyright | Installed by Serena's pinned UV invocation; analyzes project files locally. |
| Playwright MCP | 0.0.86 | [Apache-2.0](https://github.com/microsoft/playwright-mcp/blob/main/LICENSE) | Installed npm executable; browser sees requested pages. Isolated contexts avoid shared profiles. |
| Browser MCP | 2.5.0 | Apache-2.0; BrowserMCP/mcp | Requires an externally paired browser extension; not needed by headless acceptance. |
| Context7 | Hosted HTTP service | [MIT source client](https://github.com/upstash/context7/blob/master/LICENSE); upstash/context7 | Queries leave the host. Send package/API questions, not source, credentials or personal data. Hosted service version is not locally pinned. |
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
