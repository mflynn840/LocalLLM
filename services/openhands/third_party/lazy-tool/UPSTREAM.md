---
noteId: "628218a0f1af11f1945c0fdb2f7dd66f"
tags: []

---

# Upstream source

This directory is a plain-file copy of [`mcp-shark/lazy-tool`](https://github.com/mcp-shark/lazy-tool/tree/06cc200e85dd916dff7c0d789b7f0fca56192ab3)
at commit `06cc200e85dd916dff7c0d789b7f0fca56192ab3`. The Go sources, tests,
docs, examples, and MIT license are retained here; there is no Git submodule.

The OpenHands image builds the `lazy-tool` binary from this source. Its catalog
and vector directories live under the persistent OpenHands state volume. The
OpenHands config in `../lazy-tool.yaml` indexes local memory, file editing,
repository context, and the vendored Context7 MCP server.
