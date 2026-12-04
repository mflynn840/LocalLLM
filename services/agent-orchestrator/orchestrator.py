"""Checkpoint-driven planner, OpenHands worker, and low-cost validator."""
import contextlib
import fcntl
import json
import tempfile
import os
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path


API = os.environ.get("OPENHANDS_API_URL", "http://openhands:8000/api")
API_KEY = os.environ.get("OPENHANDS_API_KEY", "")
LLM = os.environ.get("LITELLM_API_URL", "http://openhands-llm-gateway:4000/v1")
LLM_KEY = os.environ.get("LITELLM_API_KEY", "")
MODEL = os.environ.get("ORCHESTRATOR_MODEL", "local-model")
STATE = Path(os.environ.get("STATE_DIR", "/state"))
WORKSPACE = os.environ.get("WORKSPACE_PATH", "/projects")


def post(url, payload, headers=None):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method="POST", headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def get(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def llm_json(system, prompt):
    result = post(LLM + "/chat/completions", {
        "model": MODEL, "temperature": 0, "max_tokens": 1200,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
    }, {"Authorization": f"Bearer {LLM_KEY}"})
    return json.loads(result["choices"][0]["message"]["content"])


def api_headers():
    return {"X-Session-API-Key": API_KEY}


def profile_id():
    settings = get(API + "/settings", api_headers())
    pid = settings.get("active_agent_profile_id")
    if not pid:
        raise RuntimeError("Select an OpenHands agent profile before starting an orchestrated task.")
    return pid


def start_worker(text, mode):
    payload = {
        "agent_profile_id": profile_id(), "workspace": {"working_dir": WORKSPACE},
        "conversation_runtime": "local", "worktree": True, "worktree_options": {"base": "head"}, "max_iterations": 24,
        "autotitle": False, "initial_message": {"role": "user", "content": [{"type": "text", "text": text}]},
        "tags": {"purpose": "orchestrated-task"},
    }
    headers = api_headers()
    if mode == "wsl":
        raise ValueError("Isolated orchestration requires Docker mode; the WSL bridge uses a shared workspace.")
    return post(API + "/conversations", payload, headers)


def wait_worker(cid, mode, timeout=1800):
    start = time.monotonic()
    headers = api_headers()
    while time.monotonic() - start < timeout:
        data = get(API + f"/conversations/{cid}", headers)
        status = data.get("execution_status")
        if status in {"finished", "error", "stuck", "paused", "waiting_for_confirmation"}:
            events = get(API + f"/conversations/{cid}/events/search?limit=100", headers)
            response = get(API + f"/conversations/{cid}/agent_final_response", headers).get("response", "")
            return status, response, events
        time.sleep(2)
    post(API + f"/conversations/{cid}/pause", {}, headers)
    return "timeout", "", {}



def save_record(path, record):
    """Persist a complete checkpoint without exposing a half-written JSON file."""
    fd, name = tempfile.mkstemp(prefix=".checkpoint-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(record, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(name)


def validate_steps(plan):
    steps = plan.get("steps") if isinstance(plan, dict) else None
    if not isinstance(steps, list) or not 2 <= len(steps) <= 6:
        raise ValueError("Planner must return 2-6 steps.")
    if any(not isinstance(step, dict) or not all(isinstance(step.get(k), str) and step[k].strip()
                                               for k in ("objective", "acceptance")) for step in steps):
        raise ValueError("Each step needs objective and acceptance strings.")
    return steps


def run(goal=None, mode="docker", max_reviews=12, resume=None):
    if mode != "docker":
        raise ValueError("Isolated orchestration requires Docker mode.")
    if not 1 <= max_reviews <= 24:
        raise ValueError("max_reviews must be between 1 and 24")
    STATE.mkdir(parents=True, exist_ok=True)
    task_id = str(uuid.UUID(str(resume))) if resume else str(uuid.uuid4())
    state_path = STATE / f"{task_id}.json"
    lock_fd = os.open(STATE / f"{task_id}.lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("This task is already running.") from None
        if resume:
            record = json.loads(state_path.read_text())
            if record["status"] == "complete":
                return record
            if goal and goal != record["goal"]:
                raise ValueError("Cannot change the goal of a resumed task.")
        else:
            if not goal:
                raise ValueError("Supply a goal or a checkpoint ID.")
            steps = validate_steps(llm_json(
                "Create a coding plan as JSON: steps is an array of 2-6 objects with objective and acceptance strings. Steps run in separate worktrees from the original repository; each must be independent. Report patches; never assume earlier changes were merged.", goal))
            record = {"id": task_id, "goal": goal, "mode": mode, "plan": steps,
                      "status": "working", "reviews": [], "step_index": 0,
                      "attempt": 0, "active_worker": None, "workers": [],
                      "max_active_workers": 1, "max_reviews": max_reviews}
            save_record(state_path, record)
        try:
            return _advance(record, state_path, max_reviews)
        except BaseException as exc:
            record["status"] = "interrupted"
            record["error_type"] = type(exc).__name__
            # The active conversation is checkpointed before polling, so resume
            # never launches a replacement over an unobserved worker.
            if record.get("active_worker"):
                try:
                    post(API + f"/conversations/{record['active_worker']}/pause", {}, api_headers())
                except Exception:
                    record["pause_failed"] = True
            save_record(state_path, record)
            raise
    finally:
        os.close(lock_fd)


def _advance(record, path, max_reviews):
    steps = record["plan"]
    while record["step_index"] < len(steps):
        if len(record["reviews"]) >= max_reviews:
            record.update(status="blocked", blocker="Review budget exhausted.")
            break
        index = record["step_index"]
        step = steps[index]
        if not record.get("active_worker"):
            prompt = (f"Complete only this independent assignment: {json.dumps(step)}\n"
                      "Work only in this conversation's isolated worktree. Preserve the base repository. "
                      "Do not implement other plan steps. Run one focused check and then finish immediately, "
                      "reporting changed files, exit codes and acceptance evidence. "
                      "Do not merge or commit into the original workspace. Report the worktree path and patch.\n"
                      + record.get("next_instruction", ""))
            worker = start_worker(prompt, record["mode"])
            record["active_worker"] = worker["id"]
            record["workers"].append({"conversation_id": worker["id"], "step": index + 1,
                                       "workspace": worker.get("workspace"), "worktree": worker.get("worktree")})
            save_record(path, record)
        cid = record["active_worker"]
        status, answer, events = wait_worker(cid, record["mode"])
        if status != "finished":
            record.update(status="blocked", blocker=f"Worker {cid} is {status}; resume it in Canvas, then resume this checkpoint.")
            break
        verdict = llm_json(
            "Read-only reviewer: compare actual event evidence against acceptance. Return JSON decision (pass/revise/blocked), reason, next_instruction. Never infer success from a report alone.",
            json.dumps({"step": step, "worker_status": status, "worker_report": answer[:5000], "events": json.dumps(events)[:9000]}))
        decision = verdict.get("decision")
        if decision not in {"pass", "revise", "blocked"}:
            raise ValueError("Reviewer returned an invalid decision.")
        record["reviews"].append({"step": index + 1, "conversation_id": cid, **verdict})
        record["active_worker"] = None
        if decision == "pass":
            record["step_index"] += 1
            record["attempt"] = 0
            record.pop("next_instruction", None)
        elif decision == "revise" and record["attempt"] < 1:
            record["attempt"] += 1
            record["next_instruction"] = verdict.get("next_instruction", verdict.get("reason", ""))
        else:
            record.update(status="blocked", blocker=verdict.get("reason", "Review failed."))
            break
        record["status"] = "working"
        save_record(path, record)
    else:
        record["status"] = "complete"
    save_record(path, record)
    return record
