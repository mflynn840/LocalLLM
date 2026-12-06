---
noteId: "87afcb70f1ac11f1945c0fdb2f7dd66f"
tags: []

---

# Upstream source

This directory is the copied `packages/mcp` package from
[`upstash/context7`](https://github.com/upstash/context7/tree/1a77754d9e40ecf82849bd55bd5917dc2116cf1c/packages/mcp)
at commit `1a77754d9e40ecf82849bd55bd5917dc2116cf1c` (package version 4.9.6).
The package source, tests, README, changelog, manifest, and MIT license are
retained here. It is ordinary repository content, not a Git submodule.

The local OpenHands image builds the upstream MCPB bundle from this package.
The adjacent `../context7-build/` files are the upstream monorepo manifests
and lockfile used for that build. Context7's API backend, parsing engine, and
crawling engine are not part of the public source and remain hosted by Upstash.
