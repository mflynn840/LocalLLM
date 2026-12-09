#!/usr/bin/env python3
"""Measure the default coding prompt, core schemas, and selected skills."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import urllib.request
from contextlib import AsyncExitStack
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client
from openhands.sdk import Agent, AgentContext, Conversation, LLM, Tool
from openhands.sdk.llm import Message, TextContent
from openhands.sdk.skills import Skill
from openhands.sdk.tool.registry import registered_tool_class
from openhands.tools.preset.default import get_default_tools

from openhands.agent_server.local_execution import VISUAL_VERIFICATION_GUIDANCE
from openhands.agent_server.qwen_token_count import (
    counter_status,
    install_exact_qwen_token_count,
)
from openhands.agent_server.skill_selection import rank_skills
from openhands.agent_server.prompt_budget import (
    DEFAULT_BASE_PROMPT_BUDGET_TOKENS,
    DEFAULT_CONTEXT_TOKENS,
    DEFAULT_OUTPUT_RESERVE_TOKENS,
    DEFAULT_TOOL_OUTPUT_BUDGET_BYTES,
    DEFAULT_TOOL_OUTPUT_BUDGET_TOKENS,
    DEFAULT_USER_REQUEST_BUDGET_TOKENS,
    resolve_context_budget,
)


API_ROOT = os.environ.get("OPENHANDS_CANVAS_API", "http://127.0.0.1:18000/api")
WORKSPACE = Path(os.environ.get("OPENHANDS_WORKSPACE_PATH", "/projects")).resolve()
CODING_QUERY = "Implement and verify a focused code change in this repository."
CORE_MCP = ("local-file-edit", "local-repo-context", "lazy-tools")

install_exact_qwen_token_count()


class PromptToolSchema:
    """Adapter for feeding raw MCP JSON Schemas through the SDK token counter."""

    def __init__(self, name: str, description: str, parameters: dict):
        self.schema = {
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": parameters,
            },
        }

    def to_openai_tool(self, add_security_risk_prediction: bool = False):
        del add_security_risk_prediction
        return self.schema


def canvas_key() -> str:
    value = os.environ.get("SESSION_API_KEY", "").strip()
    if value:
        return value
    key_file = Path("/home/openhands/.openhands/agent-canvas/api-key.txt")
    if key_file.is_file():
        return key_file.read_text(encoding="utf-8").strip()
    raise RuntimeError("Canvas session API key is unavailable")


def get_json(path: str) -> dict:
    request = urllib.request.Request(
        API_ROOT + path,
        headers={"X-Session-API-Key": canvas_key()},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response)


def native_tool_schemas(specs: list[Tool]) -> list:
    schemas = []
    for spec in specs:
        tool_class = registered_tool_class(spec.name)
        if tool_class is None:
            continue
        # Resolving a tool against an isolated conversation asks the SDK for
        # the exact action schema without invoking the tool or an LLM.
        schemas.append(spec)
    return schemas


async def list_core_mcp_schemas(config: dict) -> list[PromptToolSchema]:
    schemas = []
    async with AsyncExitStack() as stack:
        for server_name in CORE_MCP:
            server = config.get(server_name)
            if not isinstance(server, dict) or not server.get("enabled", True):
                raise RuntimeError(f"Default coding MCP is not enabled: {server_name}")
            transport = server.get("transport", "streamable-http")
            if transport == "stdio":
                command = server.get("command")
                if not isinstance(command, str) or not command:
                    raise RuntimeError(f"Default coding stdio MCP has no command: {server_name}")
                params = StdioServerParameters(
                    command=command,
                    args=[str(arg) for arg in server.get("args", [])],
                    env=server.get("env") or None,
                )
                reader, writer = await stack.enter_async_context(stdio_client(params))
            elif transport in ("streamable-http", "sse"):
                url = server.get("url")
                if not url:
                    raise RuntimeError(f"Default coding HTTP MCP has no URL: {server_name}")
                reader, writer = await stack.enter_async_context(streamable_http_client(url))
            else:
                raise RuntimeError(f"Unsupported MCP transport for prompt measurement: {server_name} ({transport})")
            session = await stack.enter_async_context(ClientSession(reader, writer))
            await session.initialize()
            for tool in (await session.list_tools()).tools:
                input_schema = getattr(tool, "input_schema", None)
                if input_schema is None:
                    input_schema = getattr(tool, "inputSchema", None)
                schema = dict(input_schema or {})
                schemas.append(PromptToolSchema(
                    f"mcp__{server_name}__{tool.name}",
                    tool.description or "",
                    schema,
                ))
    return schemas


async def main() -> None:
    profile = get_json("/agent-profiles/default")["profile"]
    settings = get_json("/settings").get("agent_settings", {})
    mcp_config = settings.get("mcp_config", {})

    all_skills_context = AgentContext(load_user_skills=True, load_project_skills=True)
    skill_rows = [
        {"name": skill.name, "description": skill.description, "content": skill.content}
        for skill in all_skills_context.skills
    ]
    selected_names = rank_skills(skill_rows, CODING_QUERY, limit=4)
    selected_skills = [
        Skill.load(WORKSPACE / "config/openhands-skills" / name / "SKILL.md", strict=True)
        for name in selected_names
        if (WORKSPACE / "config/openhands-skills" / name / "SKILL.md").is_file()
    ]
    suffix = profile.get("system_message_suffix") or ""
    suffix = "\n\n".join(part for part in (suffix, VISUAL_VERIFICATION_GUIDANCE) if part)
    if selected_skills:
        suffix += (
            "\n<task-skill-selection>\n"
            "Only request-relevant skills are listed. Use the native skill invocation tool "
            "to load a selected skill's full instructions when needed.\n"
            "</task-skill-selection>"
        )
    context = AgentContext(skills=selected_skills, system_message_suffix=suffix)

    resolved_context = int(os.environ.get("OPENHANDS_DEFAULT_CONTEXT", DEFAULT_CONTEXT_TOKENS))
    reserve = int(os.environ.get("OPENHANDS_OUTPUT_RESERVE_TOKENS", DEFAULT_OUTPUT_RESERVE_TOKENS))
    budget = resolve_context_budget(resolved_context, reserve)
    llm = LLM(
        model=os.environ.get("OPENHANDS_DEFAULT_MODEL_ID", "litellm_proxy/local-model"),
        api_key="local-token-count-only",
        max_input_tokens=budget["input_tokens"],
        max_output_tokens=budget["output_reserve_tokens"],
    )

    # Match the default profile's explicitly pinned native tools. A temporary
    # conversation resolves their real SDK schemas but sends no model request.
    profile_tools = profile.get("tools") or [
        {"name": "terminal"}, {"name": "file_editor"},
        {"name": "task_tracker"}, {"name": "switch_llm"},
    ]
    available_native = {spec.name: spec for spec in get_default_tools(enable_browser=False)}
    native_specs = [available_native[item["name"]] for item in profile_tools
                    if item.get("name") in available_native]
    agent = Agent(llm=llm, tools=native_specs, agent_context=context)
    with tempfile.TemporaryDirectory(prefix="openhands-prompt-ledger-") as temp_dir:
        conversation = Conversation(agent, workspace=temp_dir, visualizer=None)
        try:
            agent._initialize(conversation.state)
            native_definitions = list(agent.tools_map.values())
            mcp_schemas = await list_core_mcp_schemas(mcp_config)
            all_schemas = [*native_definitions, *mcp_schemas]
            system_message = Message(
                role="system",
                content=[TextContent(text=agent.static_system_message)],
            )
            system_and_schema_tokens = llm.get_token_count(
                [system_message],
                tools=all_schemas,
                add_security_risk_prediction=True,
            )
            selected_skill_text = "\n\n".join(skill.content for skill in selected_skills)
            skill_text_tokens = llm.get_token_count([
                Message(role="user", content=[TextContent(text=selected_skill_text)])
            ]) if selected_skill_text else 0
        finally:
            conversation.close()

    static_tokens = system_and_schema_tokens + skill_text_tokens
    planned_total = (
        DEFAULT_BASE_PROMPT_BUDGET_TOKENS
        + DEFAULT_USER_REQUEST_BUDGET_TOKENS
        + DEFAULT_TOOL_OUTPUT_BUDGET_TOKENS
        + budget["output_reserve_tokens"]
    )
    token_count_status = counter_status()
    exact_model_tokenizer = (
        token_count_status["exact_calls"] > 0
        and token_count_status["fallback_calls"] == 0
    )
    result = {
        "profile": "default coding",
        "model": llm.model,
        "context_tokens": budget["context_tokens"],
        "input_limit_tokens": budget["input_tokens"],
        "base_system_plus_enabled_schema_tokens": system_and_schema_tokens,
        "selected_skill_text_tokens": skill_text_tokens,
        "static_prompt_total_tokens": static_tokens,
        "static_prompt_budget_tokens": DEFAULT_BASE_PROMPT_BUDGET_TOKENS,
        "user_request_budget_tokens": DEFAULT_USER_REQUEST_BUDGET_TOKENS,
        "one_tool_result_budget_bytes": DEFAULT_TOOL_OUTPUT_BUDGET_BYTES,
        "one_tool_result_budget_tokens_upper_bound": DEFAULT_TOOL_OUTPUT_BUDGET_TOKENS,
        "output_reserve_tokens": budget["output_reserve_tokens"],
        "condenser_trigger_tokens": budget["condenser_trigger_tokens"],
        "planned_total_tokens": planned_total,
        "planned_total_fits_context": planned_total <= budget["context_tokens"],
        "static_prompt_fits_budget": static_tokens <= DEFAULT_BASE_PROMPT_BUDGET_TOKENS,
        "native_tool_count": len(native_definitions),
        "core_mcp_tool_count": len(mcp_schemas),
        "selected_skills": [skill.name for skill in selected_skills],
        "token_counter": (
            "Strata Qwen4 /v1/chat/completions/count_tokens via OpenHands LLM.get_token_count"
            if exact_model_tokenizer
            else "OpenHands LLM.get_token_count SDK fallback estimate"
        ),
        "model_tokenizer_exact": exact_model_tokenizer,
        "token_counter_status": token_count_status,
    }
    print(json.dumps(result, indent=2, sort_keys=True))
    if not result["planned_total_fits_context"] or not result["static_prompt_fits_budget"]:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
