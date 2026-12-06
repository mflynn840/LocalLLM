---
noteId: "c641ca80f1ae11f1945c0fdb2f7dd66f"
tags: []

---

# Microsoft Playwright MCP vendor record

- Upstream: <https://github.com/microsoft/playwright-mcp>
- Commit: `1c3292069e5e04b6f206734eaa64464c6fc10cea`
- Package version: `@playwright/mcp` 0.0.86
- License: Apache-2.0, retained at `upstream/LICENSE`

The unmodified upstream checkout is stored in `upstream/`. Its package is a
small CLI wrapper; the Playwright MCP tool implementation is provided by
`playwright-core`, whose exact version and dependency tree are pinned in the
upstream `package-lock.json`. The OpenHands image installs those production
dependencies with lifecycle scripts disabled, then launches the vendored
`cli.js` over stdio. OpenHands keeps the `npm-playwright-mcp` server ID for
compatibility with saved settings and browser skill selection.
