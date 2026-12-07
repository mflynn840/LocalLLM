"""Conversation-scoped MCP transport suspension for the local agent server."""

from __future__ import annotations

import asyncio
import logging
from typing import Any


logger = logging.getLogger(__name__)


def _conversation_mcp_clients(conversation: Any) -> list[Any]:
    agent = getattr(conversation, "agent", None)
    tools_map = getattr(agent, "tools_map", {}) or {}
    clients: dict[int, Any] = {}
    for tool in tools_map.values():
        try:
            executor = tool.as_executable().executor
        except Exception:
            continue
        client = getattr(executor, "client", None)
        if (
            client is not None
            and callable(getattr(client, "call_async_from_sync", None))
            and callable(getattr(client, "close", None))
            and callable(getattr(client, "is_connected", None))
            and not getattr(client, "_closed", False)
        ):
            clients[id(client)] = client
    return list(clients.values())


async def suspend_conversation_mcp_transports(
    conversation: Any,
    *,
    timeout: float = 10.0,
) -> int:
    """Stop this conversation's idle MCP servers but keep clients reusable.

    OpenHands keeps finished and paused conversation objects in memory so they
    can be resumed. That also keeps their stdio MCP subprocesses alive. Walk
    only this conversation's tool map and close each distinct MCP transport;
    another conversation's clients are never looked up or touched. MCPClient
    stays open, so its normal reconnect path starts a fresh server on demand.
    """
    async def close_client(client: Any) -> bool:
        try:
            if not client.is_connected():
                return False
            await asyncio.to_thread(
                client.call_async_from_sync,
                client.close,
                timeout=timeout,
            )
            return True
        except Exception:
            logger.warning(
                "Failed to suspend MCP transport for conversation %s",
                getattr(conversation, "id", "unknown"),
                exc_info=True,
            )
            return False

    results = await asyncio.gather(
        *(close_client(client) for client in _conversation_mcp_clients(conversation))
    )
    suspended = sum(results)
    if suspended:
        logger.info(
            "Suspended %s MCP transport(s) for conversation %s",
            suspended,
            getattr(conversation, "id", "unknown"),
        )
    return suspended


async def close_conversation_mcp_clients(conversation: Any) -> int:
    """Permanently close this conversation's MCP clients during teardown.

    ``MCPClient.sync_close`` shuts down the client loop and force-kills only
    stdio process groups owned by that client if graceful transport close
    leaves children behind. It is reserved for EventService teardown; normal
    run completion uses the reusable transport suspension above.
    """
    clients = _conversation_mcp_clients(conversation)

    async def close_client(client: Any) -> bool:
        sync_close = getattr(client, "sync_close", None)
        if not callable(sync_close):
            return False
        try:
            await asyncio.to_thread(sync_close)
            return True
        except Exception:
            logger.warning(
                "Failed to close MCP client for conversation %s",
                getattr(conversation, "id", "unknown"),
                exc_info=True,
            )
            return False

    results = await asyncio.gather(*(close_client(client) for client in clients))
    closed = sum(results)
    if closed:
        logger.info(
            "Closed %s MCP client(s) for conversation %s",
            closed,
            getattr(conversation, "id", "unknown"),
        )
    return closed
