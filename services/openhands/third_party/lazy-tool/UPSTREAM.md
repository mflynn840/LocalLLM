# Upstream source

This directory is a plain-file copy of [`mcp-shark/lazy-tool`](https://github.com/mcp-shark/lazy-tool/tree/06cc200e85dd916dff7c0d789b7f0fca56192ab3)
at commit `06cc200e85dd916dff7c0d789b7f0fca56192ab3`. The Go sources, tests,
docs, examples, and MIT license are retained here; there is no Git submodule.

The OpenHands image builds the `lazy-tool` binary from this source. Its catalog
and vector directories live under the persistent OpenHands state volume. The
OpenHands config in `../lazy-tool.yaml` indexes local memory, file editing,
repository context, and the vendored Context7 MCP server.

## Local extension: environment-backed HTTP headers

The local-memory source requires `X-API-Key`, while upstream Lazy Tool does
not provide per-source HTTP authentication. The following local changes add
`headers_env` source configuration, resolve header values from environment
variables at load time, attach them only to that source's HTTP requests, and
disable redirects for credential-bearing sources so credentials are never
forwarded to a different endpoint:

- `internal/config/sources.go` and `internal/config/sources_test.go`
- `pkg/models/source.go`
- `internal/connectors/factory.go` and `internal/connectors/factory_test.go`
- `../lazy-tool.yaml` and `scripts/openhands/configure-openhands-mcp.py`

The API key is passed to the Lazy Tool process through its MCP environment and
is not stored in the YAML source config. `go test ./...` covers environment
resolution, required credentials, and redirect protection. Preserve this
extension when updating the vendored upstream snapshot.
