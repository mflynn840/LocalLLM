---
noteId: "e8ed6120f1bd11f1a8dbef37b03ca7dd"
tags: []

---

# Upstream source

The complete tracked package source tree for
[modelcontextprotocol/servers](https://github.com/modelcontextprotocol/servers/tree/e849e7cd19678b358ec1cd0465a74e122b6443c1/src/sequentialthinking)
is copied into `upstream/` at commit
`e849e7cd19678b358ec1cd0465a74e122b6443c1` (package version 2.2.1). The
upstream MIT/Apache-2.0 transition license, README, changelog, source, tests
and TypeScript configuration are retained. A package-local npm lockfile is
generated from the declared dependencies for reproducible image builds.

OpenHands builds the package with Node.js 24 and installs its locked
production dependencies in the OpenHands image. It registers the resulting
stdio server under `sequential-thinking` and sets `DISABLE_THOUGHT_LOGGING=true`
so thought contents are not written to the server's stderr logs.
