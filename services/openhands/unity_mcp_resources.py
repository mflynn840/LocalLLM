"""Expose Unity MCP resources as ordinary tools for OpenHands agents."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlsplit

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.server.mcpserver import MCPServer


UNITY_MCP_URL = os.environ.get("UNITY_MCP_URL", "http://unity-mcp:8080/mcp")
MAX_RESOURCE_TEXT_CHARS = 250_000
MAX_RESOURCE_BLOB_CHARS = 350_000

server = MCPServer("Unity MCP Resources")


def _validate_resource_uri(uri: str) -> str:
    value = uri.strip()
    parsed = urlsplit(value)
    if (len(value) > 2048 or parsed.scheme != "mcpforunity" or not parsed.netloc
            or parsed.username is not None or parsed.password is not None):
        raise ValueError("uri must be a valid mcpforunity:// resource URI.")
    return value


def _resource_to_dict(resource: Any) -> dict[str, Any]:
    if hasattr(resource, "model_dump"):
        return resource.model_dump(mode="json", by_alias=True, exclude_none=True)
    return dict(resource)


def _bound_content(item: dict[str, Any]) -> dict[str, Any]:
    text = item.get("text")
    if isinstance(text, str) and len(text) > MAX_RESOURCE_TEXT_CHARS:
        item["text"] = text[:MAX_RESOURCE_TEXT_CHARS]
        item["truncated"] = True
        item["original_characters"] = len(text)
    blob = item.get("blob")
    if isinstance(blob, str) and len(blob) > MAX_RESOURCE_BLOB_CHARS:
        item["blob"] = blob[:MAX_RESOURCE_BLOB_CHARS]
        item["truncated"] = True
        item["original_characters"] = len(blob)
    return item


async def _with_unity_session(operation):
    async with streamable_http_client(UNITY_MCP_URL) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            return await operation(session)


@server.tool()
async def list_unity_resources() -> dict[str, Any]:
    """List read-only resources exposed by the connected Unity MCP server."""

    async def list_all(session: ClientSession) -> dict[str, Any]:
        resources = await session.list_resources()
        templates = await session.list_resource_templates()
        return {
            "success": True,
            "resources": [_resource_to_dict(item) for item in resources.resources],
            "resource_templates": [_resource_to_dict(item) for item in templates.resource_templates],
        }

    return await _with_unity_session(list_all)


@server.tool()
async def read_unity_resource(uri: str) -> dict[str, Any]:
    """Read a Unity MCP resource by URI, for example mcpforunity://editor/state."""
    resource_uri = _validate_resource_uri(uri)

    async def read_one(session: ClientSession) -> dict[str, Any]:
        result = await session.read_resource(resource_uri)
        contents = [_bound_content(_resource_to_dict(item)) for item in result.contents]
        return {"success": True, "uri": resource_uri, "contents": contents}

    return await _with_unity_session(read_one)


if __name__ == "__main__":
    server.run(transport="stdio")
