---
noteId: "b3e8ba50f1be11f1a8dbef37b03ca7dd"
tags: []

---

# Upstream source

`upstream/` contains the runtime package and its build metadata from
[doobidoo/mcp-memory-service](https://github.com/doobidoo/mcp-memory-service),
release 13.2.2, commit `820c7f007222419a9341cc0e8b98401bd36b7ac3`.

The upstream Apache-2.0 `LICENSE`, `NOTICE`, README, changelog, `pyproject.toml`,
`uv.lock`, and complete `src/mcp_memory_service/` package are retained.
Development tests, documentation site, and client-specific integrations are not
needed to build and run this service. `VENDOR_MANIFEST.sha256` records every
vendored upstream file.

The container installs the upstream project in its own locked Python
environment. Compose runs the upstream Streamable HTTP transport on the private
Docker network, uses the local BGE embedding API, and persists the SQLite-vec
database in the `memory-mcp-data` volume. OpenHands and Open WebUI keep using the
existing `http://memory-mcp:8000/mcp` endpoint.
