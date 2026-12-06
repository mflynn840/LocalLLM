---
noteId: "7b9f5ab0f1bd11f1a8dbef37b03ca7dd"
tags: []

---

# Upstream source

The complete tracked source tree for [blazickjp/arxiv-mcp-server](https://github.com/blazickjp/arxiv-mcp-server) is copied into `upstream/` at commit `aeb82ecf0e3d6e44d6d1b0341aaef35be5d19df1` (release `0.8.2`). The Apache-2.0 license, README, changelog, package metadata, source, upstream tests, skill, and `uv.lock` are retained. `VENDOR_MANIFEST.sha256` records every copied file.

OpenHands installs this project with `uv sync --locked --no-dev` into its isolated Python tools environment. The `arxiv` MCP entry launches that environment's `arxiv-mcp-server` executable and stores papers under `/home/openhands/.openhands/arxiv-papers`.
