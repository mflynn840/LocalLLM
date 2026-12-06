---
noteId: "ffbe0b30f1b711f1a8dbef37b03ca7dd"
tags: []

---

# Upstream source

The complete tracked source tree for [kkruglik/mlflow-mcp](https://github.com/kkruglik/mlflow-mcp) is copied into `upstream/` at commit `ee7681417bbc7fc9036085bc122266f98d00f8e0` (release `v0.4.1`). The upstream MIT license, README, changelog, package metadata, source, CI files, and `uv.lock` are retained. `VENDOR_MANIFEST.sha256` records every copied file.

OpenHands installs this project with `uv sync --locked --no-dev` into the persistent Python tools volume. This uses the upstream lockfile and keeps its MCP Python SDK 1.x isolated from the MCP SDK used by OpenHands. OpenHands registers the resulting `mlflow-mcp` executable under the existing `mlflow` server ID and passes `MLFLOW_TRACKING_URI` (defaulting to local SQLite storage).
