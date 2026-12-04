"""Disposable server for discovery updates, timeouts, crashes and cleanup."""
import asyncio
import os
from fastmcp import FastMCP, Context
import mcp.types
server = FastMCP('lifecycle')

@server.tool()
def identity(value: int) -> int:
    """Return a number unchanged."""
    return value

@server.tool()
def process_id() -> int:
    """Expose only this disposable process ID for cleanup assertions."""
    return os.getpid()

@server.tool()
async def delay(seconds: float) -> str:
    """Sleep to test client cancellation and subsequent reuse."""
    await asyncio.sleep(seconds)
    return 'awake'

@server.tool()
async def expose_tool(ctx: Context) -> str:
    """Add a tool and send the MCP list-change notification."""
    def multiplied(value: int) -> int:
        """Multiply by three after dynamic discovery."""
        return value * 3
    server.add_tool(multiplied)
    await ctx.send_notification(mcp.types.ToolListChangedNotification())
    if hasattr(server, 'notify_tools_changed'):
        await server.notify_tools_changed()
    return 'added'

@server.tool()
def crash() -> str:
    """Terminate only this disposable MCP process."""
    os._exit(7)

if __name__ == '__main__':
    server.run(transport='stdio', show_banner=False)
