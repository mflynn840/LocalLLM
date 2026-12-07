#!/usr/bin/env python3
"""Run the opt-in Canvas delegation smoke against the configured local model."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path


API_ROOT = os.environ.get("OPENHANDS_CANVAS_API", "http://127.0.0.1:18000/api")
PROFILE_NAME = "Delegating-Engineer"
AGENT_NAMES = {"repo-scout", "test-runner", "diff-reviewer", "scoped-implementer"}
WORKSPACE = Path(os.environ.get("OPENHANDS_WORKSPACE_PATH", "/projects")).resolve()
PROMPT = (
    "Use the repo-scout sub-agent to list every service defined in compose.yaml, "
    "then report the list. Do not edit files."
)


def api_key() -> str:
    value = os.environ.get("SESSION_API_KEY", "").strip()
    if value:
        return value
    key_path = Path("/home/openhands/.openhands/agent-canvas/api-key.txt")
    if key_path.is_file():
        return key_path.read_text(encoding="utf-8").strip()
    raise RuntimeError("Canvas session API key is unavailable")


KEY = api_key()


def request(path: str, method: str = "GET", payload=None):
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        API_ROOT + path,
        data=body,
        method=method,
        headers={
            "X-Session-API-Key": KEY,
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Canvas API returned HTTP {error.code} for {method} {path}") from error


def find_task_observations(value):
    if isinstance(value, dict):
        if value.get("subagent") == "repo-scout" and value.get("status") == "completed":
            yield value
        for child in value.values():
            yield from find_task_observations(child)
    elif isinstance(value, list):
        for child in value:
            yield from find_task_observations(child)


def main() -> None:
    profile = request("/agent-profiles/" + PROFILE_NAME.replace(" ", "%20"))["profile"]
    tool_names = {item.get("name") for item in profile.get("tools") or []}
    if "task_tool_set" not in tool_names:
        raise RuntimeError(f"{PROFILE_NAME} does not expose task_tool_set")

    home_agents = Path.home() / ".agents" / "agents"
    available = {path.stem for path in home_agents.glob("*.md")}
    if not AGENT_NAMES <= available:
        raise RuntimeError(f"Mounted agent definitions missing: {sorted(AGENT_NAMES - available)}")

    settings = request("/settings", "GET")
    base_llm = settings.get("agent_settings", {}).get("llm", {})
    if not str(base_llm.get("model", "")).endswith("/local-model"):
        raise RuntimeError("Canvas default profile is not configured for the local LiteLLM route")

    payload = {
        "agent_profile_id": profile["id"],
        "workspace": {"working_dir": str(WORKSPACE)},
        "max_iterations": 20,
        "autotitle": False,
        "tags": {
            "purpose": "qwen-subagent-verification",
            "localmodel": os.environ.get("OPENHANDS_DEFAULT_MODEL_ALIAS", "qwen4-35b-a3b-heretic"),
            "localquant": os.environ.get("OPENHANDS_DEFAULT_MODEL_QUANT", "Q4_K_M"),
            "localcontext": "32768",
        },
        "initial_message": {
            "role": "user",
            "content": [{"type": "text", "text": PROMPT}],
        },
    }
    conversation = request("/conversations", "POST", payload)
    conversation_id = conversation["id"]
    path = "/conversations/" + conversation_id
    started = time.monotonic()
    timeout = int(os.environ.get("OPENHANDS_SUBAGENT_VERIFY_TIMEOUT", "600"))
    status = "unknown"
    answer = ""
    observations = []
    try:
        if Path(conversation["workspace"]["working_dir"]).resolve() != WORKSPACE:
            raise RuntimeError("Canvas changed the requested workspace")
        while time.monotonic() - started < timeout:
            status = request(path).get("execution_status", "unknown")
            if status in {"finished", "error", "stuck", "paused", "waiting_for_confirmation"}:
                break
            time.sleep(0.5)
        else:
            request(path + "/interrupt", "POST")
            raise TimeoutError(f"Canvas delegation did not finish within {timeout} seconds")

        answer = request(path + "/agent_final_response").get("response") or ""
        raw_events = request(path + "/events/search?limit=200")
        events = raw_events.get("items", raw_events.get("events", []))
        observations = list(find_task_observations(events))
        passed = (
            status == "finished"
            and bool(observations)
            and "litellm" in answer.lower()
            and "openhands" in answer.lower()
        )
        result = {
            "passed": passed,
            "profile": PROFILE_NAME,
            "status": status,
            "delegated_repo_scout": bool(observations),
            "task_status": observations[-1].get("status") if observations else None,
            "mentions_litellm": "litellm" in answer.lower(),
            "mentions_openhands": "openhands" in answer.lower(),
            "elapsed_seconds": round(time.monotonic() - started, 1),
        }
        print(json.dumps(result, sort_keys=True))
        if not passed:
            raise SystemExit(1)
    finally:
        try:
            request(path, "DELETE")
        except Exception:
            pass


if __name__ == "__main__":
    main()
