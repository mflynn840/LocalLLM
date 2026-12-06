"""Disposable stdio MCP used to exercise OpenHands' real agent tool registry."""

import os

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer


server = MCPServer("OpenHands agent MCP probe")
expected_server_id = os.environ["MCP_PROBE_SERVER_ID"]


@server.tool()
def agent_mcp_probe(server_id: str, nonce: str) -> dict[str, str]:
    """Return a server-specific receipt for an OpenHands agent MCP call."""
    if server_id != expected_server_id:
        raise ValueError("The MCP server ID does not match this process.")
    return {"server_id": expected_server_id, "nonce": nonce, "status": "called"}


if __name__ == "__main__":
    server.run(transport="stdio")
