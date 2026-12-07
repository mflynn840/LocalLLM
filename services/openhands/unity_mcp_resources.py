"""Expose Unity MCP resources as ordinary tools for OpenHands agents."""

from __future__ import annotations

import os
import json
from typing import Any
from typing import Literal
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


def _json_payload(value: Any) -> dict[str, Any] | None:
    """Extract a JSON object from MCP's structured result or text content."""
    structured = getattr(value, "structuredContent", getattr(value, "structured_content", None))
    if hasattr(value, "model_dump"):
        try:
            value = value.model_dump(mode="json", by_alias=True)
        except TypeError:
            value = value.model_dump()
    content = value.get("content", []) if isinstance(value, dict) else getattr(value, "content", [])
    if isinstance(value, dict):
        structured = value.get("structuredContent", value.get("structured_content", structured))
    if isinstance(structured, dict):
        return structured
    for item in content:
        text = item.get("text") if isinstance(item, dict) else getattr(item, "text", None)
        if not isinstance(text, str):
            continue
        try:
            parsed = json.loads(text)
        except (TypeError, ValueError):
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


def _remote_error(result: Any, payload: dict[str, Any] | None) -> str | None:
    is_error = getattr(result, "isError", getattr(result, "is_error", False))
    if payload is not None and payload.get("success") is False:
        error = payload.get("error") or payload.get("message")
        return str(error or "Unity MCP reported a failure.")
    if is_error:
        if payload:
            return str(payload.get("error") or payload.get("message") or "Unity MCP tool failed.")
        return "Unity MCP tool failed without a structured error."
    if payload is None:
        return "Unity MCP returned no structured JSON result."
    return None


def _clean_filters(value: list[str] | None, name: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"{name} must be a list of strings.")
    if len(value) > 10:
        raise ValueError(f"{name} accepts at most 10 entries per run.")
    result = []
    for item in value:
        if not isinstance(item, str) or not item.strip() or len(item) > 200:
            raise ValueError(f"Each {name} entry must be a non-empty string of at most 200 characters.")
        result.append(item.strip())
    return result


def _short_text(value: Any, limit: int = 1500) -> str | None:
    return value[:limit] if isinstance(value, str) and value else None


def _test_job_report(payload: dict[str, Any], job_id: str, mode: str, wait_seconds: int) -> dict[str, Any]:
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    status = str(data.get("status") or "unknown").lower()
    result = data.get("result") if isinstance(data.get("result"), dict) else {}
    summary = result.get("summary") if isinstance(result.get("summary"), dict) else {}
    results = result.get("results") if isinstance(result.get("results"), list) else []
    failures = []
    for case in results:
        if not isinstance(case, dict) or str(case.get("state", "")).lower() in {"passed", "success"}:
            continue
        failures.append({key: _short_text(case.get(source), limit)
                         for key, source, limit in (
                             ("name", "fullName", 300),
                             ("state", "state", 80),
                             ("message", "message", 1500),
                             ("stack_trace", "stackTrace", 1500),
                         ) if _short_text(case.get(source), limit) is not None})
        if len(failures) == 10:
            break
    return {
        "success": True,
        "job_id": job_id,
        "mode": mode,
        "status": status,
        "waited_seconds": wait_seconds,
        "summary": {key: summary[key] for key in (
            "total", "passed", "failed", "skipped", "durationSeconds", "resultState"
        ) if key in summary},
        "failures": failures,
        "error": _short_text(data.get("error"), 1500),
        "next_step": (
            "The test job is still running. Do not start it again; inspect this job once with get_test_job "
            "or report the job ID and current progress."
            if status in {"running", "queued", "pending"} else None
        ),
    }


@server.tool()
async def inspect_unity_test_capabilities() -> dict[str, Any]:
    """Return a compact live inventory of Unity testing and playtest tools."""

    async def inspect(session: ClientSession) -> dict[str, Any]:
        available = await session.list_tools()
        tools = list(getattr(available, "tools", []))
        by_name = {item.name: item for item in tools}
        relevant_names = ("run_tests", "get_test_job", "manage_editor", "manage_camera", "read_console")
        relevant = [
            {"name": name, "description": by_name[name].description}
            for name in relevant_names if name in by_name
        ]
        test_runner = "run_tests" in by_name and "get_test_job" in by_name
        runtime_input = [
            item.name for item in tools
            if any(token in item.name.lower() for token in ("simulate_key", "runtime_input", "send_input"))
        ]
        resources = await session.list_resources()
        uris = [item.uri for item in getattr(resources, "resources", [])]
        return {
            "unity_mcp_reachable": True,
            "unity_test_framework": {
                "available": test_runner,
                "modes": ["EditMode", "PlayMode"] if test_runner else [],
                "bounded_runner": "run_unity_tests",
            },
            "editor_playmode_controls": "manage_editor" in by_name,
            "game_view_screenshots": "manage_camera" in by_name,
            "console_checks": "read_console" in by_name,
            "runtime_input_tools": runtime_input,
            "runtime_input_note": (
                "No runtime input tool is exposed by this Unity MCP connection. Use the host Unity CLI's "
                "targeted `unity command --query <term>` search once if a live input smoke test is needed."
                if not runtime_input else None
            ),
            "resources": uris,
            "tools": relevant,
        }

    try:
        return await _with_unity_session(inspect)
    except Exception as exc:
        return {"unity_mcp_reachable": False, "error": str(exc)[:1500]}


@server.tool()
async def run_unity_tests(
    mode: Literal["EditMode", "PlayMode"] = "EditMode",
    test_names: list[str] | None = None,
    group_names: list[str] | None = None,
    category_names: list[str] | None = None,
    assembly_names: list[str] | None = None,
    run_all: bool = False,
    wait_timeout_seconds: int = 30,
) -> dict[str, Any]:
    """Run one bounded Unity Test Framework job and return its result summary.

    Use a test, group, category, or assembly filter for a focused run. Set
    run_all=true only when a full suite was requested. The tool starts one job,
    waits once for at most 60 seconds, and never retries or restarts the run.
    """
    if wait_timeout_seconds < 5 or wait_timeout_seconds > 60:
        return {"success": False, "error": "wait_timeout_seconds must be between 5 and 60."}
    try:
        filters = {
            "test_names": _clean_filters(test_names, "test_names"),
            "group_names": _clean_filters(group_names, "group_names"),
            "category_names": _clean_filters(category_names, "category_names"),
            "assembly_names": _clean_filters(assembly_names, "assembly_names"),
        }
    except ValueError as exc:
        return {"success": False, "error": str(exc)}
    selected = {name: value for name, value in filters.items() if value}
    if run_all and selected:
        return {"success": False, "error": "Use run_all=true without filters, or provide filters without run_all."}
    if not run_all and not selected:
        return {
            "success": False,
            "error": "Provide a test, group, category, or assembly filter. Set run_all=true to confirm a full-suite run.",
        }

    start_arguments: dict[str, Any] = {
        "mode": mode,
        "include_failed_tests": True,
        "init_timeout": 30000 if mode == "PlayMode" else 15000,
        **selected,
    }

    async def run_once(session: ClientSession) -> dict[str, Any]:
        start_result = await session.call_tool("run_tests", arguments=start_arguments)
        start_payload = _json_payload(start_result)
        start_error = _remote_error(start_result, start_payload)
        if start_error:
            return {"success": False, "mode": mode, "error": start_error}
        start_data = start_payload.get("data") if isinstance(start_payload.get("data"), dict) else start_payload
        job_id = start_data.get("job_id")
        if not isinstance(job_id, str) or not job_id:
            return {"success": False, "mode": mode, "error": "Unity MCP accepted the request but returned no test job ID."}

        poll_result = await session.call_tool("get_test_job", arguments={
            "job_id": job_id,
            "include_failed_tests": True,
            "wait_timeout": wait_timeout_seconds,
        })
        poll_payload = _json_payload(poll_result)
        poll_error = _remote_error(poll_result, poll_payload)
        if poll_error:
            return {"success": False, "mode": mode, "job_id": job_id, "error": poll_error}
        return _test_job_report(poll_payload, job_id, mode, wait_timeout_seconds)

    try:
        return await _with_unity_session(run_once)
    except Exception as exc:
        return {
            "success": False,
            "mode": mode,
            "error": f"Unity MCP test request failed: {str(exc)[:1400]}",
            "next_step": "Inspect editor state once and diagnose the reported failure before another test request.",
        }


if __name__ == "__main__":
    server.run(transport="stdio")
