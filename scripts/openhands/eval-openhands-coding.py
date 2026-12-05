"""Run a real OpenHands SDK agent against an isolated coding fixture."""

from __future__ import annotations

import json
import os
import tempfile
import time
import urllib.request
from pathlib import Path

from openhands.sdk import Agent, AgentContext, Conversation, LLM, Tool
from openhands.sdk.conversation.exceptions import ConversationRunError
from openhands.sdk.event import ActionEvent, MessageEvent, ObservationEvent
from openhands.sdk.mcp.config import MCPServer
from openhands.tools.terminal import TerminalTool


REPO = Path(os.environ["EVAL_CODING_REPO"]).resolve()
WORKSPACE = os.environ.get("OPENHANDS_WORKSPACE_PATH", "/projects")
if not (REPO / ".openhands-coding-eval").is_file():
    raise SystemExit("Refusing to run: fixture marker file is missing.")


def main() -> None:
    api_key = os.environ.get("SESSION_API_KEY", "").strip()
    settings = {}
    if api_key:
        request = urllib.request.Request(
            "http://127.0.0.1:18000/api/settings",
            headers={"X-Session-API-Key": api_key},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            settings = json.load(response)
    configured_tools = settings.get("agent_settings", {}).get("mcp_config", {})
    mcp_config = {
        name: MCPServer.model_validate(configured_tools[name])
        for name in ("local-file-edit", "local-repo-context")
        if name in configured_tools and configured_tools[name].get("enabled", True)
    }
    context = settings.get("agent_settings", {}).get("agent_context") or {}
    prompt = f"""Work only in this disposable repository: {REPO}. Start with `cd {REPO}` in the terminal.

This repository is unfamiliar. Inspect its README, implementation, tests, and Git status.
Make a short implementation plan, then run the existing tests before editing. They intentionally
expose a bug: parse_bool currently uses Python truthiness, so textual false values are parsed as
true and invalid values are accepted.

Implement reliable boolean parsing in settings.py. Preserve bool inputs; accept true/false,
yes/no, on/off, and 1/0 strings case-insensitively with surrounding whitespace; raise
ValueError for anything else. Before editing, inspect README.md, settings.py, tests, and Git
status, then run the existing tests once and identify the failure. Edit settings.py, append
focused tests for every accepted token, mixed case, whitespace, bool inputs, and invalid
values to tests/test_settings.py, and update README.md. Run the full test command once after
editing, inspect the final diff and whitespace check, then finish with a concise summary.
Do not repeat a successful inspection or test command and do not inspect evaluation scripts.
Do not commit changes."""
    agent = Agent(
        llm=LLM(
            model=os.environ["LLM_MODEL"],
            base_url=os.environ["LLM_BASE_URL"],
            api_key=os.environ["LLM_API_KEY"],
            num_retries=1,
            retry_min_wait=1,
            max_output_tokens=2400,
            timeout=max(500, int(os.environ.get("OPENHANDS_LLM_TIMEOUT", "500"))),
            max_input_tokens=int(os.environ.get("CONTEXT_SIZE", "120000")),
            native_tool_calling=True,
            temperature=(settings.get("agent_settings", {}).get("llm") or {}).get("temperature"),
            reasoning_effort=(settings.get("agent_settings", {}).get("llm") or {}).get("reasoning_effort"),
        ),
        tools=[Tool(name=TerminalTool.name, params={
            "terminal_type": "subprocess",
            "shell_path": "/usr/local/bin/openhands-host-terminal",
        })],
        mcp_config=mcp_config,
        include_default_tools=["FinishTool"],
        agent_context=AgentContext(system_message_suffix=context.get("system_message_suffix", "")),
    )
    events = []
    error = None
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="openhands-coding-eval-") as persistence:
        conversation = Conversation(
            agent,
            workspace=WORKSPACE,
            persistence_dir=persistence,
            max_iteration_per_run=30,
            visualizer=None,
            callbacks=[events.append],
        )
        try:
            conversation.send_message(prompt)
            conversation.run()
        except ConversationRunError as exc:
            error = str(exc).split("\n", 1)[0]
        finally:
            stats = conversation.conversation_stats.model_dump(mode="json")
            conversation.close()

    messages = [
        event.llm_message for event in events
        if isinstance(event, MessageEvent) and event.llm_message.role == "assistant"
    ]
    answer = " ".join(
        getattr(block, "text", "") for block in messages[-1].content
    ) if messages else ""
    finishes = [
        event.action for event in events
        if isinstance(event, ActionEvent) and event.tool_name == "finish"
    ]
    if finishes and getattr(finishes[-1], "message", None):
        answer = finishes[-1].message
    actions = [event for event in events if isinstance(event, ActionEvent) and event.tool_name != "finish"]
    observations = [event for event in events if isinstance(event, ObservationEvent) and event.tool_name != "finish"]
    observed_initial_failure = any(
        "FAILED" in str(event.observation) or "AssertionError" in str(event.observation)
        for event in observations
    )
    summary = {
        "status": "error" if error else "finished",
        "seconds": round(time.monotonic() - started, 1),
        "tools": [event.tool_name for event in actions],
        "tool_errors": sum(bool(getattr(event.observation, "is_error", False)) for event in observations),
        "initial_test_failure_observed": observed_initial_failure,
        "agent_response": answer,
        "stats": stats,
    }
    print("OPENHANDS_CODING_EVAL " + json.dumps(summary, ensure_ascii=False), flush=True)
    if error:
        raise SystemExit(f"OpenHands agent failed: {error}")


if __name__ == "__main__":
    main()
