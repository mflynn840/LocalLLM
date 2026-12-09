#!/usr/bin/env python3
"""Verify six background Qwen children can start, poll, and return results."""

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
    "Run a read-only async delegation check. Start exactly six independent `repo-scout` children in two "
    "batches of three. Start the first three, then start the remaining three as soon as those calls return "
    "IDs; do not poll between batches. Do not inspect files yourself or edit anything. Use the "
    "current repository root for relative paths. Each child must run only its assigned single search and "
    "report the file, matching line number, and a one-sentence finding.\n\n"
    "1. Run `rg -n DEFAULT_QUANT .env.example` and report the default quantization.\n"
    "2. Run `rg -n STRATA_PARALLEL compose.yaml` and report the inference slot count.\n"
    "3. Run `rg -n OPENHANDS_DEFAULT_CONTEXT compose.yaml` and report the parent context default.\n"
    "4. Run `rg -n OPENHANDS_SUBAGENT_CONTEXT compose.yaml` and report the child context default.\n"
    "5. Run `rg -n OPENHANDS_UNITY_PROJECT_PATH compose.yaml` and report the mounted Unity path.\n"
    "6. Run `rg -n OPENHANDS_QWEN_TEMPERATURE compose.yaml` and report the Qwen temperature.\n\n"
    "Give each child its matching numbered assignment and tell it to make no edits. If a task call is rejected "
    "without returning a task ID, correct and retry that assignment once with shorter arguments. Never duplicate "
    "a task ID already returned; stop if a retry is rejected. After all six task "
    "calls return IDs, call `task_poll` once with all six IDs and wait_seconds=30. Then poll all and only "
    "the still-running IDs together, with wait_seconds=30, for at most 12 calls. Do not start more "
    "children beyond those six; report a second rejection. Synthesize all six results only after they are terminal."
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
        if (
            isinstance(value.get("task_id"), str)
            and value.get("subagent") == "repo-scout"
            and value.get("status") in {"running", "completed", "error", "timed_out"}
        ):
            yield value
        for child in value.values():
            yield from find_task_observations(child)
    elif isinstance(value, list):
        for child in value:
            yield from find_task_observations(child)


def observation_text(value):
    if isinstance(value.get("result"), str):
        return value["result"]
    if isinstance(value.get("text"), str):
        return value["text"]
    content = value.get("content")
    if isinstance(content, list):
        return "\n".join(
            item.get("text", "") for item in content if isinstance(item, dict)
        )
    return ""


def find_poll_batches(value):
    if isinstance(value, dict):
        tasks = value.get("tasks")
        if isinstance(tasks, list) and tasks and all(
            isinstance(item, dict) and isinstance(item.get("task_id"), str)
            for item in tasks
        ):
            yield tasks
        for child in value.values():
            yield from find_poll_batches(child)
    elif isinstance(value, list):
        for child in value:
            yield from find_poll_batches(child)


def main() -> None:
    profile = request("/agent-profiles/" + PROFILE_NAME.replace(" ", "%20"))["profile"]
    tool_names = {item.get("name") for item in profile.get("tools") or []}
    if "task_tool_set" not in tool_names:
        raise RuntimeError(f"{PROFILE_NAME} does not expose task_tool_set")
    if os.environ.get("OPENHANDS_ASYNC_SUBAGENTS", "true").lower() not in {
        "1", "true", "yes", "on",
    }:
        raise RuntimeError("Async subagents are disabled; set OPENHANDS_ASYNC_SUBAGENTS=true")
    if int(os.environ.get("OPENHANDS_SUBAGENT_MAX_ACTIVE", "6")) < 6:
        raise RuntimeError("Six-child verification requires OPENHANDS_SUBAGENT_MAX_ACTIVE >= 6")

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
        "max_iterations": 32,
        "autotitle": False,
        "tags": {
            "purpose": "qwen-subagent-verification",
            # The normal UI defaults this installation to My PC (WSL), which
            # deliberately omits TaskToolSet because worker shells cannot be
            # safely routed through that host-only terminal bridge. Exercise
            # real async task orchestration on the shared container runtime.
            "localterminal": "container",
            "localmodel": os.environ.get(
                "MODEL_QUEUE_BACKEND_ALIAS",
                os.environ.get("OPENHANDS_DEFAULT_MODEL_ALIAS", "qwen4-35b-a3b-heretic"),
            ),
            "localquant": os.environ.get(
                "MODEL_QUEUE_BACKEND_QUANT", os.environ.get("DEFAULT_QUANT", "Q6_K"),
            ),
            "localcontext": os.environ.get("OPENHANDS_DEFAULT_CONTEXT", "200000"),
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
    events = []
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
        raw_events = request(path + "/events/search?limit=100&sort_order=TIMESTAMP_DESC")
        events = raw_events.get("items", raw_events.get("events", []))
        observations = list(find_task_observations(events))
        latest = {}
        for observation in reversed(observations):
            latest[observation["task_id"]] = observation
        started_ids = {
            item["task_id"] for item in observations if item.get("status") == "running"
        }
        poll_batches = list(find_poll_batches(events))
        polled_ids = {
            item.get("task_id")
            for batch in poll_batches
            for item in batch
            if item.get("subagent") == "repo-scout"
        }
        completed = [
            latest[task_id] for task_id in started_ids
            if latest.get(task_id, {}).get("status") == "completed"
        ]
        results_present = len(completed) == 6 and all(
            bool(observation_text(item)) for item in completed
        )
        passed = (
            status == "finished"
            and len(started_ids) == 6
            and len(completed) == 6
            and results_present
            and any(len({item.get("task_id") for item in batch}) == 6 for batch in poll_batches)
            and started_ids <= polled_ids
            and bool(answer.strip())
        )
        result = {
            "passed": passed,
            "profile": PROFILE_NAME,
            "execution_mode": payload["tags"]["localterminal"],
            "status": status,
            "child_count": len(started_ids),
            "completed_child_count": len(completed),
            "task_ids": sorted(started_ids),
            "poll_batch_count": len(poll_batches),
            "all_six_ids_polled_together": any(
                len({item.get("task_id") for item in batch}) == 6 for batch in poll_batches
            ),
            "child_results_nonempty": results_present,
            "synthesis_nonempty": bool(answer.strip()),
            "elapsed_seconds": round(time.monotonic() - started, 1),
        }
        if not passed:
            result["conversation_id"] = conversation_id
            result["event_outline"] = [
                {
                    "type": item.get("type") or item.get("event_type"),
                    "tool_name": item.get("tool_name"),
                    "keys": sorted(item.keys()) if isinstance(item, dict) else [],
                }
                for item in events
                if isinstance(item, dict)
            ]
            debug_path = Path("/tmp/qwen-subagent-verification-events.json")
            debug_path.write_text(json.dumps(events, indent=2), encoding="utf-8")
            result["events_file"] = str(debug_path)
        print(json.dumps(result, sort_keys=True))
        if not passed:
            raise SystemExit(1)
    finally:
        keep = os.environ.get("OPENHANDS_SUBAGENT_VERIFY_KEEP_CONVERSATION", "false").lower() in {
            "1", "true", "yes", "on",
        }
        if not keep and locals().get("passed", False):
            try:
                request(path, "DELETE")
            except Exception:
                pass


if __name__ == "__main__":
    main()
