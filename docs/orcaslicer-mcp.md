---
noteId: "ab14ba40f1ab11f1945c0fdb2f7dd66f"
tags: []

---

# OrcaSlicer MCP in OpenHands

OpenHands runs the vendored OrcaSlicer MCP as `local-orcaslicer`. It controls a
running OrcaSlicer through the authenticated Remote API. The connection values
are supplied to the OpenHands container through its environment, so the API
token is not stored in the saved MCP server configuration.

1. In OrcaSlicer, enable the Remote API and copy its URL and token. The connector
   supports the OrcaSlicer MCP build and the stock OrcaSlicer plugin described in
   the [upstream setup guide](../services/openhands/orcaslicer_mcp/UPSTREAM_README.md).
2. Set `ORCA_API_URL` and `ORCA_API_TOKEN` in the private `.env` file. For an
   OrcaSlicer running on the Docker host, `http://host.docker.internal:13130` is
   the usual URL. The OpenHands container has a `host.docker.internal` host
   mapping. The API must listen on an interface reachable from that container;
   a loopback-only listener on the host cannot accept container connections.
3. If OrcaSlicer requires its Remote API to bind beyond host loopback, keep its
   token enabled and use the host firewall to limit access to the Docker bridge.
   The Remote API can change slicer settings and start slices, so do not expose
   its port to an untrusted network.
4. Rebuild and restart the OpenHands service after changing this integration:

   ```sh
   docker compose --profile openhands build openhands
   docker compose --profile openhands up -d openhands
   ```

The `local-orcaslicer` MCP is registered at startup and is selected for Orca,
3D printing, slicer, filament, and printer tasks. Start a CAD conversation and
ask which printer and filament presets are active; the agent should call
`get_status` and report the values returned by OrcaSlicer. `local-3mf-maker`
remains available for creating and validating 3MF files without a running
slicer.
