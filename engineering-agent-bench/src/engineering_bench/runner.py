from __future__ import annotations

import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from .agents import Agent
from .artifacts import FileArtifactStore
from .context import compact, estimate
from .core import (
    ROOT,
    Model,
    ProcessManager,
    State,
    Store,
    Task,
    hash_file,
    hash_tree,
    log,
    new_id,
    resources,
    run_command,
    validate,
    validate_model,
)
from .evaluation import evaluate
from .execution import create as create_execution
from .inference import InferenceCancelled, InferenceError, request
from .metrics import InferenceUsage
from .monitor import ResourceSampler
from .qwen_tokenizer import configured_counter
from .scheduler import DeviceLocks, ExclusiveScheduler
from .supervisor import Supervisor, SupervisorError, review_model
from .tool_registry import ToolRegistry

SYSTEM = (
    "You are an engineering coding agent. Inspect and repair the task workspace, run the required "
    "environment setup and verification, and test your work. When calling a tool, provide every "
    "required argument in its JSON object. In particular, the command tool requires a non-empty "
    "`command` string; never call it with empty arguments or `{}`. Use read_file to inspect files "
    "and command to run shell commands. Commands run through `/bin/sh`; use POSIX shell syntax, "
    "or explicitly invoke `bash -lc` for Bash-only syntax. When piping tests or builds through "
    "`tee`, `tail`, or another command, use `bash -o pipefail -lc` so a failing test remains a "
    "failing command. For Docker tasks, each command runs in a fresh isolated "
    "container: `/workspace` is the persistent task directory, while `/tmp` and other container "
    "paths do not persist between commands. Keep generated files under the task workspace and do "
    "not access host filesystem paths. Avoid revisiting decisions without new evidence; make a "
    "workable plan, then implement and validate it incrementally. Prefer focused source searches "
    "over repeatedly listing or rereading broad parts of the environment. Keep natural-language "
    "responses concise and use tools to make progress; do not emit large code blocks in message "
    "text when `write_file` is available."
)


def prepare_workspace(task: Task, workspace: Path) -> str:
    """Create a fresh run workspace from the immutable task starter."""
    shutil.copytree(task.path / "starter", workspace, symlinks=False)
    shutil.copytree(task.path / "public_tests", workspace / "public_tests")
    if (task.path / "assets").is_dir():
        shutil.copytree(task.path / "assets", workspace / "assets", symlinks=True)
    agent_prompt = (task.path / "PROMPT.md").read_text()
    if task.requires_environment_setup:
        environment_instructions = ROOT / "docs/agent_environment_contract.md"
        agent_prompt += "\n\n" + environment_instructions.read_text()
    if task.supervisor.checklist_path:
        agent_prompt += f"\n\nA public checklist is available at {task.supervisor.checklist_path}. Inspect it and update items only when completed and verified.\n"
    (workspace / "PROMPT.md").write_text(agent_prompt)
    (workspace / "REQUIREMENTS.md").write_text((task.path / "REQUIREMENTS.md").read_text())
    if task.supervisor.checklist_path:
        public_checklist = task.path / task.supervisor.checklist_path
        if public_checklist.is_file():
            target_checklist = workspace / task.supervisor.checklist_path
            target_checklist.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(public_checklist, target_checklist)
    return agent_prompt


def model_request(
    model: Model,
    messages: list[dict[str, Any]],
    remaining: float | None = None,
    token_limit: int | None = None,
    tools: list[dict[str, Any]] | None = None,
    cancel: Path | None = None,
) -> dict[str, Any]:
    return request(
        model,
        messages,
        ToolRegistry().definitions() if tools is None else tools,
        remaining,
        token_limit,
        cancel=cancel,
    )


def fake_actions() -> list[dict[str, Any]]:
    return [
        {
            "name": "command",
            "arguments": {
                "command": "ls -la; cat *.py; python3 -m unittest discover -s public_tests"
            },
        },
        {
            "name": "write_file",
            "arguments": {
                "path": "prices.py",
                "content": "def subtotal(prices):\n    return sum(prices)\n",
            },
        },
        {
            "name": "write_file",
            "arguments": {
                "path": "discount.py",
                "content": "def apply_discount(total, rate):\n    return total * (1 - rate)\n",
            },
        },
        {
            "name": "write_file",
            "arguments": {
                "path": "report.py",
                "content": "import json\nfrom prices import subtotal\nfrom discount import apply_discount\n\ndef calculate(prices, rate):\n    return round(apply_discount(subtotal(prices), rate), 2)\n\nif __name__ == '__main__':\n    with open('results.json', 'w') as f:\n        json.dump({'total': calculate([10, 20], 0.1)}, f)\n",
            },
        },
        {
            "name": "command",
            "arguments": {
                "command": "python3 -m unittest discover -s public_tests && python3 report.py"
            },
        },
    ]


def report(directory: Path, summary: dict[str, Any]) -> None:
    import plotly.graph_objects as go
    from plotly.offline import plot

    score = summary.get("score")
    fig = go.Figure(go.Bar(x=["Independent score"], y=[score]))
    fig.update_layout(title="Smoke benchmark result", yaxis_range=[0, 100])
    html = "<h1>Engineering benchmark</h1><p>Missing measurements are unavailable.</p>" + plot(
        fig, include_plotlyjs=True, output_type="div"
    )
    (directory / "report.html").write_text(html)


def run(
    task: Task,
    model: Model,
    output_root: Path,
    on_created: Callable[[str], None] | None = None,
    agent: Agent | None = None,
    shared_hardware: bool = False,
    recovery: bool = True,
    cancel_marker: Path | None = None,
) -> tuple[str, State]:
    if shared_hardware and recovery:
        raise ValueError("shared runs require coordinator-managed recovery")
    scheduler = ExclusiveScheduler(output_root, shared=shared_hardware)
    scheduler.acquire()
    devices = [f"gpu:{item.lower()}" for item in task.gpu_devices] + [
        f"device:{Path(item).resolve()}" for item in task.device_paths
    ]
    devices += [
        f"hardware:{item}"
        for item in task.required_hardware
        if not (item == "nvidia_gpu" and task.gpu_devices)
        and not (item == "hailo8" and task.device_paths)
    ]
    locks = DeviceLocks(output_root, devices, cancel_marker)
    try:
        locks.acquire()
        return _run(task, model, output_root, on_created, agent or Agent(id="native"), recovery)
    finally:
        locks.release()
        scheduler.release()


def _run(
    task: Task,
    model: Model,
    output_root: Path,
    on_created: Callable[[str], None] | None,
    agent: Agent,
    recovery: bool,
) -> tuple[str, State]:
    run_id = new_id()
    directory = output_root / run_id
    directory.mkdir(parents=True, mode=0o700)
    for sub in ("logs", "metrics", "artifacts", "evaluation"):
        (directory / sub).mkdir()
    if recovery:
        from .docker_volume import cleanup_orphans

        cleanup_orphans(output_root)
    store = Store(output_root)
    if recovery:
        store.recover_interrupted()
    store.create(run_id, task.id, model.id, directory)
    log(directory / "logs/lifecycle.jsonl", {"state": State.PENDING, "reason": None})
    if on_created is not None:
        on_created(run_id)
    started = time.monotonic()
    tokens = 0
    tool_count = 0
    failed_tool_calls = 0
    max_context_bytes = 0
    max_context_tokens: int | None = None
    input_tokens = 0
    input_bytes = 0
    usage_sources: set[str] = {"estimate"} if model.backend == "fake" else set()
    token_counts_complete = True
    request_count = 0
    retry_count = 0
    reasoning_tokens: int | None = None
    cached_tokens: int | None = None
    reasoning_complete = True
    cached_complete = True
    inference_seconds = 0.0
    tool_seconds = 0.0
    ttft_samples: list[float] = []
    compactions = 0
    context_removed_bytes = 0
    context_removed_tokens = 0
    state = State.FAILED
    failure = None
    failure_category: str | None = None
    manager: ProcessManager | None = None
    secret = os.getenv(model.api_key_env, "") if model.api_key_env else ""
    secrets = [secret] if secret else []
    tokenizer_secret = (
        os.getenv(model.tokenizer_api_key_env, "") if model.tokenizer_api_key_env else ""
    )
    if tokenizer_secret and tokenizer_secret not in secrets:
        secrets.append(tokenizer_secret)
    token_counter = configured_counter(model)
    supervisor = Supervisor(task.supervisor)
    supervisor_seconds = 0.0
    supervisor_decision: str | None = None
    sampler: ResourceSampler | None = None

    def redact(value: Any) -> Any:
        if isinstance(value, str):
            for sensitive in secrets:
                value = value.replace(sensitive, "[REDACTED]")
            return value
        if isinstance(value, list):
            return [redact(item) for item in value]
        if isinstance(value, dict):
            return {redact(key): redact(item) for key, item in value.items()}
        return value

    def safe_log(path: Path, event: dict[str, Any]) -> None:
        log(path, redact(event))

    def transition(s: State, reason: str | None = None, category: str | None = None) -> None:
        safe_reason = redact(reason)
        store.transition(run_id, s, safe_reason, category)
        safe_log(
            directory / "logs/lifecycle.jsonl",
            {"state": s, "reason": reason, "monotonic": time.monotonic()},
        )

    try:
        transition(State.VALIDATING)
        from urllib.parse import urlsplit

        if model.endpoint:
            endpoint = urlsplit(model.endpoint)
            if endpoint.username or endpoint.password or endpoint.query or endpoint.fragment:
                state, failure, failure_category = (
                    State.BLOCKED,
                    "endpoint must not contain credentials or query parameters",
                    "task_configuration",
                )
                raise RuntimeError(failure)
        if secret and (
            (model.endpoint and secret in model.endpoint)
            or (agent.command and secret in agent.command)
        ):
            state, failure, failure_category = (
                State.BLOCKED,
                "configured credential must not be embedded in endpoint or agent command",
                "task_configuration",
            )
            raise RuntimeError(failure)
        model_errors = validate_model(model)
        # A reviewed host-side external agent may be tasked with preparing its
        # own declared runtime. Do not reject it merely because a task-local
        # dependency is absent from the host before that setup can run.
        external_environment_setup = (
            agent.kind == "external"
            and task.execution_backend == "local"
            and task.requires_environment_setup
        )
        errors = validate(
            task,
            check_environment=not external_environment_setup,
            skip_local_dependencies=external_environment_setup,
        )
        try:
            supervisor.model = review_model(task.supervisor)
            supervisor.token_counter = configured_counter(supervisor.model)
            if supervisor.model and supervisor.model.api_key_env:
                review_secret = os.getenv(supervisor.model.api_key_env, "")
                if review_secret:
                    secrets.append(review_secret)
                    if supervisor.model.endpoint and review_secret in supervisor.model.endpoint:
                        errors.append("supervisor credential must not be embedded in its endpoint")
            if supervisor.model and supervisor.model.tokenizer_api_key_env:
                review_tokenizer_secret = os.getenv(supervisor.model.tokenizer_api_key_env, "")
                if review_tokenizer_secret and review_tokenizer_secret not in secrets:
                    secrets.append(review_tokenizer_secret)
                if (
                    review_tokenizer_secret
                    and supervisor.model.tokenizer_endpoint
                    and review_tokenizer_secret in supervisor.model.tokenizer_endpoint
                ):
                    errors.append(
                        "supervisor tokenizer credential must not be embedded in its endpoint"
                    )
        except (OSError, ValueError) as exc:
            errors.append(f"supervisor configuration invalid: {exc}")
        if any(
            sensitive in (agent.command or "") or sensitive in (agent.resume_command or "")
            for sensitive in secrets
        ):
            errors.append("agent commands must not embed configured credentials")
        (directory / "resolved_config.yaml").write_text(
            yaml.safe_dump(
                redact(
                    {
                        "task": task.model_dump(mode="json"),
                        "model": model.model_dump(mode="json"),
                        "agent": agent.model_dump(mode="json"),
                    }
                )
            )
        )
        if model_errors:
            state, failure, failure_category = (
                State.BLOCKED,
                "; ".join(model_errors),
                "inference_backend",
            )
            raise RuntimeError(failure)
        if agent.kind == "external" and task.benchmark_mode != "productivity":
            errors.append(
                "external agent token telemetry is unavailable; use a productivity profile"
            )
        result_root = output_root.resolve()
        for mount in task.read_only_mounts:
            source = mount.source.resolve()
            if (
                source == result_root
                or source.is_relative_to(result_root)
                or result_root.is_relative_to(source)
            ):
                errors.append(f"dataset mount overlaps the result root: {mount.source}")
        if errors:
            state, failure = State.BLOCKED, "; ".join(errors)
            failure_category = (
                "missing_dependency_or_hardware"
                if any(
                    word in failure.lower()
                    for word in ("hardware", "dependency", "docker image", "device")
                )
                else "task_configuration"
            )
            raise RuntimeError(failure)
        transition(State.PREPARING)
        workspace = directory / "workspace"
        agent_prompt = prepare_workspace(task, workspace)
        try:
            revision = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=5,
                check=True,
            ).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            revision = None
        try:
            dirty = bool(
                subprocess.run(
                    ["git", "status", "--porcelain", "--untracked-files=no"],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    timeout=5,
                    check=True,
                ).stdout.strip()
            )
        except (OSError, subprocess.SubprocessError):
            dirty = None
        image_id = None
        evaluator_image_id = None
        if task.execution_backend == "docker":
            try:
                image_id = subprocess.run(
                    ["docker", "image", "inspect", "--format", "{{.Id}}", task.docker_image],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=True,
                ).stdout.strip()
            except (OSError, subprocess.SubprocessError):
                pass
            if task.evaluator_image:
                try:
                    evaluator_image_id = subprocess.run(
                        [
                            "docker",
                            "image",
                            "inspect",
                            "--format",
                            "{{.Id}}",
                            task.evaluator_image,
                        ],
                        capture_output=True,
                        text=True,
                        timeout=10,
                        check=True,
                    ).stdout.strip()
                except (OSError, subprocess.SubprocessError):
                    pass
        from .gpu import sample as gpu_sample

        provenance = {
            "git_revision": revision,
            "git_tracked_files_dirty": dirty,
            "starter_sha256": hash_tree(task.path / "starter"),
            "docker_image_id": image_id,
            "evaluator_image_id": evaluator_image_id,
            "dependencies": {
                name: importlib.metadata.version(name)
                for name in ("pydantic", "typer", "httpx", "psutil", "plotly")
            },
            "hardware_inventory": gpu_sample(),
            "task_version": task.version,
            "prompt_sha256": hash_file(task.path / "PROMPT.md"),
            "resolved_prompt_sha256": hash_file(workspace / "PROMPT.md"),
            "python": sys.version,
            "platform": platform.platform(),
            "model": model.id,
            "model_server_version": None,
        }
        (directory / "environment.json").write_text(json.dumps(provenance, indent=2))
        manager = create_execution(task, workspace, directory / "logs/commands")
        manager.agent_env = {"BENCH_MODEL": model.model} if agent.kind == "external" else {}
        if agent.kind == "external":
            for name in agent.credential_environment:
                value = os.getenv(name)
                if not value:
                    raise ValueError(
                        f"external agent credential environment variable is missing: {name}"
                    )
                manager.agent_env[name] = value
                secrets.append(value)
        manager.disk_budget_bytes = task.max_disk_bytes
        if agent.kind == "external" and model.endpoint:
            from urllib.parse import urlsplit

            endpoint = urlsplit(model.endpoint)
            if endpoint.username or endpoint.password or endpoint.query or endpoint.fragment:
                raise ValueError("endpoint must not contain credentials or query parameters")
            manager.agent_env["BENCH_ENDPOINT"] = model.endpoint
        manager.task_seed = task.random_seed
        manager.secrets = list(secrets)
        registry = ToolRegistry(task.permitted_tools)
        manager.max_concurrent_processes = task.max_concurrent_processes
        manager.max_log_bytes = max(
            1, min(16 * 1024 * 1024, task.max_disk_bytes // task.max_tool_calls)
        )
        transition(State.RUNNING)
        started = time.monotonic()
        safe_log(directory / "metrics/resources.jsonl", resources())
        sampler = ResourceSampler(directory / "metrics/resources.csv", server_pid=model.server_pid)
        sampler.start()
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": agent_prompt},
        ]
        actions = fake_actions() if model.backend == "fake" else []
        index = 0
        last_action = ""
        repeat_count = 0
        recent_tools: list[dict[str, Any]] = []

        active_manager = manager

        def final_attempt(final: str) -> bool:
            nonlocal supervisor_seconds, supervisor_decision
            mode = task.supervisor.mode
            if mode == "none":
                return True
            if supervisor.reprompts >= task.supervisor.max_reprompts:
                supervisor_decision = "reprompt_limit_reached"
                safe_log(
                    directory / "logs/supervisor.jsonl",
                    {"event": "reprompt_limit_reached", "reprompts": supervisor.reprompts},
                )
                return True
            remaining_time = task.timeout_seconds - (time.monotonic() - started)
            if remaining_time <= 0:
                raise TimeoutError("wall time exhausted before supervisor review")
            before_review = time.monotonic()
            try:
                checklist = (
                    active_manager.read_file(task.supervisor.checklist_path)
                    if task.supervisor.checklist_path
                    else None
                )
                if checklist is not None and len(checklist.encode("utf-8")) >= 16000:
                    raise ValueError("public checklist exceeds the 16000-byte review limit")
                visible_tools = (
                    recent_tools
                    if task.supervisor.share_tool_output
                    else [
                        {"name": item["name"], "success": item["success"]} for item in recent_tools
                    ]
                )
                decision, telemetry = supervisor.review(
                    redact(agent_prompt),
                    redact(final),
                    redact(checklist),
                    redact(visible_tools),
                    directory,
                    remaining_time,
                    directory / "cancel.request",
                )
            except InferenceCancelled:
                raise
            except Exception as exc:
                safe_log(
                    directory / "logs/supervisor.jsonl",
                    {"event": "review_failed", "error": f"{type(exc).__name__}: {exc}"},
                )
                if (
                    isinstance(exc, TimeoutError)
                    and time.monotonic() - started >= task.timeout_seconds
                ):
                    raise
                raise SupervisorError(
                    f"supervisor review failed: {type(exc).__name__}: {exc}"
                ) from exc
            finally:
                supervisor_seconds += time.monotonic() - before_review
            if len(decision.instruction) > task.supervisor.max_feedback_chars:
                raise SupervisorError("supervisor instruction exceeds maximum length")
            supervisor_decision = decision.action
            telemetry["tool_output_shared"] = task.supervisor.share_tool_output
            safe_log(
                directory / "logs/supervisor.jsonl",
                {"mode": mode, "decision": decision.model_dump(), "telemetry": telemetry},
            )
            if decision.action == "finish":
                return True
            supervisor.reprompts += 1
            instruction = redact(decision.instruction)
            if agent.kind == "external":
                active_manager.write_file("SUPERVISOR_FEEDBACK.md", instruction)
                active_manager.agent_env["BENCH_SUPERVISOR_FEEDBACK"] = "SUPERVISOR_FEEDBACK.md"
            else:
                messages.append({"role": "user", "content": instruction})
            safe_log(directory / "logs/agent.jsonl", {"supervisor_reprompt": instruction})
            return False

        try:
            if agent.kind == "external":
                command = agent.command or ""
                while True:
                    remaining_time = task.timeout_seconds - (time.monotonic() - started)
                    if remaining_time <= 0:
                        state = State.TIMED_OUT
                        break
                    started_external = time.monotonic()
                    external = run_command(
                        manager, command, ".", remaining_time, directory / "cancel.request"
                    )
                    tool_seconds += time.monotonic() - started_external
                    if manager.infrastructure_failure(external["exit_code"]):
                        raise RuntimeError("execution backend failed to launch the external agent")
                    output_size = Path(external["log"]).stat().st_size
                    external["output"] = manager.status(
                        external["pid"], max(0, output_size - 12000)
                    )["output"]
                    safe_log(
                        directory / "logs/agent.jsonl",
                        {
                            "external_agent": agent.id,
                            "output": external["output"],
                            "exit_code": external["exit_code"],
                            "telemetry": "unavailable",
                        },
                    )
                    state = (
                        State.CANCELLED
                        if external["cancelled"]
                        else State.TIMED_OUT
                        if external["timed_out"]
                        else State.COMPLETED
                        if external["exit_code"] == 0
                        else State.FAILED
                    )
                    if state == State.FAILED:
                        failure, failure_category = (
                            "external agent exited unsuccessfully",
                            "agent_behavior",
                        )
                    if state != State.COMPLETED or final_attempt(external["output"]):
                        break
                    command = agent.resume_command or agent.command or ""
            while agent.kind == "native":
                if (directory / "cancel.request").exists():
                    state, failure = State.CANCELLED, "cancelled by user"
                    break
                remaining = task.timeout_seconds - (time.monotonic() - started)
                if remaining <= 0:
                    state = State.TIMED_OUT
                    break
                if tokens >= task.max_generated_tokens:
                    state = State.TOKEN_BUDGET_EXHAUSTED
                    break
                if request_count >= task.max_inference_requests:
                    state, failure = State.FAILED, "inference request budget exhausted"
                    break
                if manager.check_workspace_budget(force=True):
                    state, failure = State.FAILED, "workspace disk budget exceeded"
                    break
                request_count += 1
                if model.backend == "fake":
                    if index >= len(actions):
                        safe_log(
                            directory / "logs/agent.jsonl", {"final_response": "Script completed."}
                        )
                        if not final_attempt("Script completed."):
                            continue
                        state = State.COMPLETED
                        break
                    action = actions[index]
                    index += 1
                    # Scripted token estimates are explicitly labelled, never treated as server usage.
                    used = max(1, len(json.dumps(action)) // 4)
                    tokens += used
                    safe_log(
                        directory / "logs/inference.jsonl",
                        {"usage_source": "estimate", "generated_tokens": used},
                    )
                    if tokens > task.max_generated_tokens:
                        state = State.TOKEN_BUDGET_EXHAUSTED
                        break
                    if action.get("name") == "__final__":
                        final = str(action.get("content", "Script completed."))
                        safe_log(
                            directory / "logs/agent.jsonl", {"attempted_final_response": final}
                        )
                        if not final_attempt(final):
                            continue
                        state = State.COMPLETED
                        break
                    calls = [action]
                elif model.backend != "fake":
                    tool_definitions = registry.definitions()
                    if token_counter is not None:
                        context_ceiling_tokens = (
                            min(model.context_window_tokens, task.context_window_tokens)
                            if task.context_window_tokens is not None
                            else model.context_window_tokens
                        )
                        reserve_tokens = model.output_reserve_tokens or model.max_tokens
                        context_limit = (
                            context_ceiling_tokens
                            - reserve_tokens
                            - model.prompt_safety_margin_tokens
                        )
                        messages, removed = compact(
                            messages,
                            context_limit,
                            tool_definitions,
                            counter=token_counter.count,
                        )
                        context_size = token_counter.count(messages, tool_definitions)
                        max_context_tokens = max(max_context_tokens or 0, context_size)
                        context_removed_tokens += removed
                        context_estimate_method = "strata_exact_tokens"
                    else:
                        context_ceiling_bytes = (
                            min(model.context_window_bytes, task.context_window_bytes)
                            if task.context_window_bytes is not None
                            else model.context_window_bytes
                        )
                        context_limit = context_ceiling_bytes - model.output_reserve_bytes
                        messages, removed = compact(messages, context_limit, tool_definitions)
                        context_size = estimate(messages, tool_definitions)
                        context_removed_bytes += removed
                        context_estimate_method = "utf8_bytes"
                    context_size_bytes = estimate(messages, tool_definitions)
                    if removed:
                        compactions += 1
                    max_context_bytes = max(max_context_bytes, context_size_bytes)
                    if input_bytes + context_size_bytes > task.max_input_bytes:
                        state, failure = (
                            State.TOKEN_BUDGET_EXHAUSTED,
                            "estimated UTF-8 input-byte budget exhausted before request",
                        )
                        break
                    input_bytes += context_size_bytes
                    before = time.monotonic()
                    data = model_request(
                        model,
                        messages,
                        remaining,
                        task.max_generated_tokens - tokens,
                        tool_definitions,
                        directory / "cancel.request",
                    )
                    inference_seconds += time.monotonic() - before
                    if data.get("_bench_ttft_seconds") is not None:
                        ttft_samples.append(data["_bench_ttft_seconds"])
                    usage_source = data.get(
                        "_bench_usage_source", "server" if model.backend == "openai" else None
                    )
                    if usage_source not in ("server", "estimate"):
                        raise ValueError(
                            "model backend must label token usage as server or estimate"
                        )
                    usage_sources.add(usage_source)
                    attempts = data.get("_bench_attempts", [])
                    retry_count += max(0, len(attempts) - 1)
                    if any(
                        attempt.get("error") and attempt.get("tokens_consumed") is None
                        for attempt in attempts
                    ):
                        token_counts_complete = False
                    choice = data["choices"][0]
                    msg = choice["message"]
                    finish_reason = choice.get("finish_reason")
                    usage = data.get("usage") or {}
                    normalized = InferenceUsage.model_validate(usage)
                    input_tokens += normalized.prompt_tokens
                    tokens += normalized.completion_tokens
                    if (
                        normalized.completion_tokens_details
                        and normalized.completion_tokens_details.reasoning_tokens is not None
                    ):
                        reasoning_tokens = (
                            reasoning_tokens or 0
                        ) + normalized.completion_tokens_details.reasoning_tokens
                    else:
                        reasoning_complete = False
                    if (
                        normalized.prompt_tokens_details
                        and normalized.prompt_tokens_details.cached_tokens is not None
                    ):
                        cached_tokens = (
                            cached_tokens or 0
                        ) + normalized.prompt_tokens_details.cached_tokens
                    else:
                        cached_complete = False
                    safe_log(
                        directory / "logs/inference.jsonl",
                        {
                            "latency_seconds": time.monotonic() - before,
                            "usage": usage,
                            "usage_source": usage_source,
                            "attempts": data.get("_bench_attempts", []),
                            "ttft_seconds": data.get("_bench_ttft_seconds"),
                            "finish_reason": finish_reason,
                            "context_size_estimate": context_size,
                            "context_size_tokens": context_size
                            if token_counter is not None
                            else None,
                            "context_size_bytes": context_size_bytes,
                            "context_estimate_method": context_estimate_method,
                        },
                    )
                    safe_log(directory / "logs/agent.jsonl", {"model_message": msg})
                    messages.append(msg)
                    if finish_reason == "length":
                        # Do not execute a possibly incomplete tool call or present it as final.
                        messages[-1] = {
                            "role": "assistant",
                            "content": msg.get("content") or "[Response truncated]",
                        }
                        messages.append(
                            {
                                "role": "user",
                                "content": (
                                    "Your last response was truncated by the output limit. "
                                    "Continue from the "
                                    "task state with one concise tool call; do not repeat the prior "
                                    "analysis or emit large code in message text."
                                ),
                            }
                        )
                        safe_log(directory / "logs/agent.jsonl", {"event": "response_truncated"})
                        continue
                    calls = []
                    for c in msg.get("tool_calls") or []:
                        calls.append(
                            {
                                "id": c["id"],
                                "name": c["function"]["name"],
                                "arguments": json.loads(c["function"]["arguments"]),
                            }
                        )
                    if tokens > task.max_generated_tokens or input_bytes > task.max_input_bytes:
                        state = State.TOKEN_BUDGET_EXHAUSTED
                        break
                    if not calls:
                        final = str(msg.get("content") or "")
                        safe_log(
                            directory / "logs/agent.jsonl", {"attempted_final_response": final}
                        )
                        if not final_attempt(final):
                            continue
                        safe_log(directory / "logs/agent.jsonl", {"final_response": final})
                        state = State.COMPLETED
                        break
                    if tokens > task.max_generated_tokens:
                        state = State.TOKEN_BUDGET_EXHAUSTED
                        break
                for action in calls:
                    if tool_count >= task.max_tool_calls:
                        state, failure = State.FAILED, "tool call budget exhausted"
                        break
                    action_name = registry.canonical_name(action.get("name", ""))
                    signature = json.dumps(
                        {"name": action_name, "arguments": action.get("arguments")},
                        sort_keys=True,
                    )
                    repeat_count = repeat_count + 1 if signature == last_action else 1
                    last_action = signature
                    if repeat_count > task.max_repeated_actions:
                        state, failure = State.FAILED, "repeated tool action limit exceeded"
                        break
                    if not registry.is_permitted(action.get("name", "")):
                        state, failure = (
                            State.FAILED,
                            f"tool is not permitted: {action.get('name')}",
                        )
                        break
                    tool_count += 1
                    before = time.monotonic()
                    tool_success = True
                    try:
                        remaining = task.timeout_seconds - (time.monotonic() - started)
                        if remaining <= 0:
                            state, failure = State.TIMED_OUT, "wall time budget exhausted"
                            break
                        result = registry.execute(
                            action,
                            manager,
                            remaining,
                            task.max_command_seconds,
                            directory / "cancel.request",
                        )
                        if action_name == "command":
                            command_result = json.loads(result)
                            tool_success = (
                                command_result.get("exit_code") == 0
                                and not command_result.get("timed_out")
                                and not command_result.get("output_limit_reached")
                                and not command_result.get("workspace_disk_budget_exceeded")
                            )
                    except (ValueError, KeyError, OSError, TypeError) as exc:
                        tool_success = False
                        result = f"tool error: {type(exc).__name__}: {exc}"
                    if not tool_success:
                        failed_tool_calls += 1
                    tool_seconds += time.monotonic() - before
                    recent_tools.append(
                        {"name": action_name, "success": tool_success, "output": result[:1000]}
                    )
                    recent_tools[:] = recent_tools[-8:]
                    safe_log(
                        directory / "logs/tools.jsonl",
                        {
                            "name": action_name,
                            "arguments": action["arguments"],
                            "result": result,
                            "success": tool_success,
                            "duration_seconds": time.monotonic() - before,
                        },
                    )
                    if manager.check_workspace_budget():
                        state = State.FAILED
                        failure = (
                            "workspace disk budget exceeded "
                            f"({manager.disk_usage_bytes} > {task.max_disk_bytes} bytes)"
                        )
                    if model.backend != "fake":
                        messages.append(
                            {"role": "tool", "tool_call_id": action["id"], "content": result}
                        )
                if failure:
                    break
        except Exception as exc:  # noqa: BLE001 - preserve artifacts on unexpected agent failures
            token_counts_complete = False
            if isinstance(exc, InferenceError):
                inference_seconds += sum(
                    attempt.get("latency_seconds", 0) for attempt in exc.attempts
                )
                retry_count += max(0, len(exc.attempts) - 1)
                safe_log(
                    directory / "logs/inference.jsonl",
                    {"attempts": exc.attempts, "error": str(exc)},
                )
            failure_category = (
                "supervisor"
                if isinstance(exc, SupervisorError)
                else "inference_backend"
                if isinstance(exc, InferenceError)
                else "model_behavior"
                if isinstance(exc, (json.JSONDecodeError, KeyError))
                else "infrastructure"
            )
            if isinstance(exc, InferenceCancelled):
                state, failure_category = State.CANCELLED, "cancelled"
            elif (
                isinstance(exc, InferenceError)
                and time.monotonic() - started >= task.timeout_seconds
            ):
                state, failure_category = State.TIMED_OUT, "budget"
            else:
                state = State.FAILED
            failure = f"agent or inference error: {type(exc).__name__}: {exc}"
        agent_wall_seconds = time.monotonic() - started
        manager.close()
        sampler.stop()
        monitor_errors = redact(sampler.errors)
        sampler = None
        terminal_state = state
        transition(State.COLLECTING_ARTIFACTS)
        snapshot = directory / "artifacts/submission"
        artifact_collection_error = None
        cleanup_error = None
        try:
            FileArtifactStore().collect(manager, snapshot, directory / "artifact_manifest.json")
        except Exception as exc:  # noqa: BLE001 - report collection failure with the original run state
            artifact_collection_error = f"{type(exc).__name__}: {exc}"
        finally:
            try:
                manager.dispose()
            except Exception as exc:  # noqa: BLE001 - retain the agent result and explain cleanup failure
                cleanup_error = f"{type(exc).__name__}: {exc}"
            manager = None
        if cleanup_error:
            safe_log(
                directory / "logs/cleanup.jsonl",
                {"status": "failed", "error": cleanup_error},
            )
            failure = (
                f"{failure}; workspace cleanup failed: {cleanup_error}"
                if failure
                else f"workspace cleanup failed: {cleanup_error}"
            )
            if terminal_state == State.COMPLETED:
                terminal_state = State.FAILED
                failure_category = "infrastructure"
            elif failure_category is None:
                failure_category = "infrastructure"
        if artifact_collection_error:
            safe_log(
                directory / "logs/artifacts.jsonl",
                {"status": "failed", "error": artifact_collection_error},
            )
            failure = (
                f"{failure}; artifact collection failed: {artifact_collection_error}"
                if failure
                else f"artifact collection failed: {artifact_collection_error}"
            )
            failure_category = "artifact_collection"
            if terminal_state == State.COMPLETED:
                terminal_state = State.FAILED
            snapshot.mkdir(parents=True, exist_ok=True)
            artifact_presence = {name: False for name in task.expected_artifacts}
            transition(State.EVALUATING, "artifact collection failed; scoring skipped")
            evaluation_seconds = 0.0
            score = None
        else:
            artifact_presence = {
                name: (snapshot / name).is_file() for name in task.expected_artifacts
            }
            transition(State.EVALUATING)
            evaluation_started = time.monotonic()
            score = None
            try:
                score_data = evaluate(task, snapshot, directory, secrets)
                score = score_data["score"]
                (directory / "evaluation/scores.json").write_text(json.dumps(score_data, indent=2))
            except Exception as exc:  # noqa: BLE001 - evaluation infrastructure failure must not become a score
                terminal_state = State.EVALUATION_FAILED
                failure_category = "evaluator"
                score = None
                failure = f"evaluation failed: {type(exc).__name__}: {exc}"
                (directory / "evaluation/evaluator.log").write_text(failure)
            evaluation_seconds = time.monotonic() - evaluation_started
        (directory / "evaluation/artifact_requirements.json").write_text(
            json.dumps(artifact_presence, indent=2)
        )
        token_source = (
            (
                next(iter(usage_sources))
                if len(usage_sources) == 1
                else "mixed"
                if usage_sources
                else "unavailable"
            )
            if agent.kind == "native"
            else "unsupported"
        )
        inference_summary = {
            "request_count": request_count if agent.kind == "native" else None,
            "retry_count": retry_count if agent.kind == "native" else None,
            "reasoning_tokens": reasoning_tokens if reasoning_complete else None,
            "cached_prompt_tokens": cached_tokens if cached_complete else None,
            "input_tokens": input_tokens
            if agent.kind == "native" and model.backend != "fake"
            else None,
            "generated_tokens": tokens if agent.kind == "native" else None,
            "token_source": token_source,
            "token_counts_complete": token_counts_complete if agent.kind == "native" else False,
            "inference_seconds": inference_seconds
            if agent.kind == "native" and model.backend != "fake"
            else None,
            "ttft_seconds": sum(ttft_samples) / len(ttft_samples) if ttft_samples else None,
            "prefill_tokens_per_second": None,
            "decode_tokens_per_second": None,
        }
        (directory / "metrics/inference.json").write_text(json.dumps(inference_summary, indent=2))
        if terminal_state == State.EVALUATION_FAILED:
            failure_category = "evaluator"
        elif terminal_state == State.FAILED and failure_category is None:
            failure_category = (
                "agent_behavior"
                if failure
                and any(
                    term in failure
                    for term in (
                        "tool call",
                        "tool is not permitted",
                        "repeated tool",
                        "inference request budget",
                    )
                )
                else "infrastructure"
            )
        elif terminal_state == State.BLOCKED:
            failure_category = "missing_dependency_or_hardware"
        elif (
            terminal_state in (State.TIMED_OUT, State.TOKEN_BUDGET_EXHAUSTED)
            and failure_category is None
        ):
            failure_category = "budget"
        elif terminal_state == State.CANCELLED:
            failure_category = "cancelled"
        if failure:
            failure = redact(failure)
        summary = {
            "run_id": run_id,
            "score": score,
            "generated_tokens": tokens if agent.kind == "native" else None,
            "token_source": token_source,
            "token_counts_complete": token_counts_complete if agent.kind == "native" else False,
            "tool_calls": tool_count if agent.kind == "native" else None,
            "failed_tool_calls": failed_tool_calls if agent.kind == "native" else None,
            "input_tokens": input_tokens
            if agent.kind == "native" and model.backend != "fake"
            else None,
            "inference_requests": request_count if agent.kind == "native" else None,
            "agent_harness": agent.id,
            "supervisor_mode": task.supervisor.mode,
            "supervisor_model": task.supervisor.review_model,
            "supervisor_reviews": supervisor.reviews,
            "supervisor_reprompts": supervisor.reprompts,
            "supervisor_last_decision": supervisor_decision,
            "supervisor_input_tokens": supervisor.input_tokens
            if task.supervisor.mode == "model" and supervisor.usage_sources
            else None,
            "supervisor_generated_tokens": supervisor.generated_tokens
            if task.supervisor.mode == "model" and supervisor.usage_sources
            else None,
            "supervisor_token_source": (
                next(iter(supervisor.usage_sources))
                if len(supervisor.usage_sources) == 1
                else "mixed"
                if supervisor.usage_sources
                else "unavailable"
            )
            if task.supervisor.mode == "model" and supervisor.usage_sources
            else None,
            "supervisor_token_counts_complete": supervisor.token_counts_complete
            if task.supervisor.mode == "model"
            else None,
            "supervisor_seconds": supervisor_seconds,
            "context_compactions": compactions if agent.kind == "native" else None,
            "input_bytes": input_bytes if agent.kind == "native" else None,
            "max_context_bytes": max_context_bytes
            if agent.kind == "native" and model.backend != "fake"
            else None,
            "max_context_tokens": max_context_tokens
            if agent.kind == "native" and token_counter is not None
            else None,
            "context_estimated_bytes_removed": context_removed_bytes
            if agent.kind == "native"
            else None,
            "context_tokens_removed": context_removed_tokens
            if agent.kind == "native" and token_counter is not None
            else None,
            "agent_wall_seconds": agent_wall_seconds,
            "inference_seconds": inference_seconds
            if agent.kind == "native" and model.backend != "fake"
            else None,
            "tool_call_seconds": tool_seconds if agent.kind == "native" else None,
            "external_agent_seconds": tool_seconds if agent.kind == "external" else None,
            "evaluation_seconds": evaluation_seconds,
            "monitor_errors": monitor_errors,
            "state": terminal_state,
            "failure": failure,
            "failure_category": failure_category,
        }
        (directory / "metrics/summary.json").write_text(json.dumps(summary, indent=2))
        transition(State.REPORTING)
        report(directory, summary)
        with store.db:
            store.db.execute("UPDATE runs SET score=? WHERE id=?", (score, run_id))
        state = terminal_state
    except Exception as exc:  # noqa: BLE001 - persist terminal state on unexpected failures
        failure = failure or f"{type(exc).__name__}: {exc}"
        if state not in (
            State.BLOCKED,
            State.TIMED_OUT,
            State.TOKEN_BUDGET_EXHAUSTED,
            State.CANCELLED,
        ):
            state = State.FAILED
        if failure_category is None:
            failure_category = "infrastructure"
    finally:
        if manager:
            try:
                manager.close()
            except Exception as exc:  # noqa: BLE001 - persist failed cleanup and do not evaluate
                state, failure_category = State.FAILED, "infrastructure"
                failure = f"process cleanup failed: {type(exc).__name__}: {exc}"
            try:
                manager.dispose()
            except Exception as exc:  # noqa: BLE001 - preserve failed cleanup state
                state, failure_category = State.FAILED, "infrastructure"
                failure = f"workspace cleanup failed: {type(exc).__name__}: {exc}"
        if sampler:
            sampler.stop()
        try:
            transition(state, failure, failure_category)
            (directory / "run_metadata.json").write_text(
                json.dumps(
                    {
                        "run_id": run_id,
                        "task": task.id,
                        "model": model.id,
                        "agent_harness": agent.id,
                        "state": state,
                        "failure_category": failure_category,
                        "random_seed": task.random_seed,
                    },
                    indent=2,
                )
            )
        finally:
            store.db.close()
    return run_id, state
