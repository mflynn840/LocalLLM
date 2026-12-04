"""Small real stdio server for local OpenHands MCP smoke tests."""
from fastmcp import FastMCP

server = FastMCP("local-test")


@server.tool()
def add_numbers(left: int, right: int) -> int:
    """Add two integers for an MCP protocol smoke test."""
    return left + right


@server.resource("test://message")
def message() -> str:
    return "local MCP resource"


if __name__ == "__main__":
    server.run(transport="stdio")
