from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import sqlite3
import stat
import subprocess
import threading
import time
import uuid
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

import psutil
import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .supervisor_config import SupervisorConfig

ROOT = Path(__file__).resolve().parents[2]
DOCKER_HELPER_IMAGE = (
    "python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
)


class State(StrEnum):
    PENDING = "PENDING"
    VALIDATING = "VALIDATING"
    PREPARING = "PREPARING"
    RUNNING = "RUNNING"
    COLLECTING_ARTIFACTS = "COLLECTING_ARTIFACTS"
    EVALUATING = "EVALUATING"
    REPORTING = "REPORTING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    TIMED_OUT = "TIMED_OUT"
    TOKEN_BUDGET_EXHAUSTED = "TOKEN_BUDGET_EXHAUSTED"
    BLOCKED = "BLOCKED"
    EVALUATION_FAILED = "EVALUATION_FAILED"
    CANCELLED = "CANCELLED"


TERMINAL_STATES = {
    State.COMPLETED,
    State.FAILED,
    State.TIMED_OUT,
    State.TOKEN_BUDGET_EXHAUSTED,
    State.BLOCKED,
    State.EVALUATION_FAILED,
    State.CANCELLED,
}
NEXT_STATE = {
    State.PENDING: State.VALIDATING,
    State.VALIDATING: State.PREPARING,
    State.PREPARING: State.RUNNING,
    State.RUNNING: State.COLLECTING_ARTIFACTS,
    State.COLLECTING_ARTIFACTS: State.EVALUATING,
    State.EVALUATING: State.REPORTING,
    State.REPORTING: State.COMPLETED,
}


class ReadOnlyMount(BaseModel):
    source: Path
    target: str


class RubricCriterion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str
    weight: float = Field(gt=0)
    max_points: float = Field(default=1, gt=0)
    gate: bool = False


class Task(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]+$")
    version: str
    ready: bool = True
    name: str
    description: str
    requires_environment_setup: bool = False
    timeout_seconds: int = Field(default=60, gt=0)
    max_generated_tokens: int = Field(default=10000, gt=0)
    max_tool_calls: int = Field(default=100, gt=0)
    max_repeated_actions: int = Field(default=5, gt=0)
    max_inference_requests: int = Field(default=1000, gt=0)
    max_input_bytes: int = Field(default=1000000, gt=0)
    max_command_seconds: int = Field(default=30, gt=0)
    max_concurrent_processes: int = Field(default=4, gt=0)
    max_disk_bytes: int = Field(default=1073741824, gt=0)
    required_hardware: list[str] = []
    required_assets: list[str] = []
    dependencies: list[str] = []
    permitted_tools: list[str] = Field(
        default_factory=lambda: [
            "read_file",
            "write_file",
            "command",
            "process_start",
            "process_status",
            "process_stop",
        ]
    )
    network_policy: Literal["none", "allowed"] = "none"
    cpu_cores: float = Field(default=2, gt=0)
    pids_limit: int = Field(default=128, ge=16, le=65536)
    memory_limit: str = Field(default="1g", pattern=r"^[1-9][0-9]*[kKmMgG]$")
    scratch_limit_bytes: int = Field(default=134217728, gt=0)
    scratch_executable: bool = False
    shared_memory_bytes: int = Field(default=67108864, gt=0)
    gpu_devices: list[str] = []
    device_paths: list[str] = []
    read_only_mounts: list[ReadOnlyMount] = []
    snapshot_excludes: list[str] = Field(default_factory=list)
    expected_artifacts: list[str] = []
    evaluator: str | None = None
    evaluator_config: dict[str, Any] = Field(default_factory=dict)
    scoring_rubric: dict[str, RubricCriterion] = Field(default_factory=dict)
    context_window_bytes: int | None = Field(default=None, gt=0)
    context_window_tokens: int | None = Field(default=None, gt=0)
    long_running_process_policy: Literal["terminate_before_evaluation"] = (
        "terminate_before_evaluation"
    )
    supervisor: SupervisorConfig = Field(default_factory=SupervisorConfig)
    random_seed: int | None = None
    benchmark_mode: Literal["capability", "productivity"] = "capability"
    execution_backend: str = Field(default="docker", pattern=r"^[a-zA-Z0-9_-]+$")
    docker_image: str = "python:3.12-slim"
    evaluator_image: str | None = None
    container_environment: list[str] = Field(default_factory=list)
    container_environment_values: dict[str, str] = Field(default_factory=dict)
    path: Path = Path(".")

    @field_validator("snapshot_excludes")
    @classmethod
    def validate_snapshot_excludes(cls, patterns: list[str]) -> list[str]:
        for pattern in patterns:
            if (
                not isinstance(pattern, str)
                or not pattern
                or pattern.startswith("/")
                or "\\" in pattern
                or "\x00" in pattern
                or ".." in Path(pattern).parts
            ):
                raise ValueError("snapshot exclusion patterns must be safe relative globs")
        return patterns


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]+$")
    backend: str = "fake"
    endpoint: str | None = None
    model: str = "fake"
    api_key_env: str | None = None
    context_window_tokens: int = Field(default=8192, gt=0)
    context_window_bytes: int | None = Field(default=32768, gt=0)
    output_reserve_bytes: int | None = Field(default=4096, ge=0)
    output_reserve_tokens: int | None = Field(default=None, ge=0)
    prompt_safety_margin_tokens: int = Field(default=0, ge=0)
    tokenizer_endpoint: str | None = None
    tokenizer_api_key_env: str | None = None
    max_tokens: int = Field(default=1024, gt=0)
    timeout_seconds: float = Field(default=60, gt=0)
    max_retries: int = Field(default=0, ge=0, le=5)
    stream: bool = False
    temperature: float | None = Field(default=None, ge=0, le=2)
    top_p: float | None = Field(default=None, gt=0, le=1)
    top_k: int | None = Field(default=None, gt=0)
    presence_penalty: float | None = Field(default=None, ge=-2, le=2)
    seed: int | None = None
    capabilities: list[str] = []
    revision: str | None = None
    quantization: str | None = None
    parameter_count: int | None = Field(default=None, gt=0)
    tool_calling_format: Literal["openai"] = "openai"
    reasoning: dict[str, Any] | None = None
    server_pid: int | None = Field(default=None, gt=0)


def validate_model(model: Model) -> list[str]:
    from urllib.parse import urlsplit

    errors = []
    if model.max_tokens > model.context_window_tokens:
        errors.append("maximum output exceeds context window")
    if model.tokenizer_endpoint:
        tokenizer_endpoint = urlsplit(model.tokenizer_endpoint)
        if (
            tokenizer_endpoint.scheme not in ("http", "https")
            or not tokenizer_endpoint.hostname
            or tokenizer_endpoint.username
            or tokenizer_endpoint.password
            or tokenizer_endpoint.query
            or tokenizer_endpoint.fragment
        ):
            errors.append("tokenizer endpoint must be an HTTP(S) URL without credentials or query")
        if not model.tokenizer_api_key_env:
            errors.append("exact tokenizer endpoint requires tokenizer_api_key_env")
        elif not os.getenv(model.tokenizer_api_key_env):
            errors.append(
                f"tokenizer authentication environment variable {model.tokenizer_api_key_env} is missing"
            )
        reserve = model.output_reserve_tokens or model.max_tokens
        if reserve + model.prompt_safety_margin_tokens >= model.context_window_tokens:
            errors.append("output reserve and prompt safety margin must fit inside the token context")
    else:
        if model.context_window_bytes is None:
            errors.append("context_window_bytes is required when exact token counting is disabled")
        if model.output_reserve_bytes is None:
            errors.append("output_reserve_bytes is required when exact token counting is disabled")
        elif model.context_window_bytes is None:
            errors.append("context_window_bytes is required when exact token counting is disabled")
        elif model.output_reserve_bytes >= model.context_window_bytes:
            errors.append("output byte reserve must be smaller than the context byte ceiling")
    if model.backend == "openai":
        if not model.endpoint:
            errors.append("OpenAI-compatible endpoint is required")
        else:
            endpoint = urlsplit(model.endpoint)
            if (
                endpoint.scheme not in ("http", "https")
                or not endpoint.hostname
                or endpoint.username
                or endpoint.password
                or endpoint.query
                or endpoint.fragment
            ):
                errors.append("endpoint must be an HTTP(S) URL without credentials or query")
        if model.api_key_env and not os.getenv(model.api_key_env):
            errors.append(f"authentication environment variable {model.api_key_env} is missing")
        for setting in ("seed", "top_k", "reasoning"):
            if getattr(model, setting) is not None and setting not in model.capabilities:
                errors.append(f"{setting} requires explicit capability declaration")
    elif model.backend != "fake":
        try:
            from .plugins import resolve

            resolve("engineering_bench.models", model.backend)
        except ValueError as exc:
            errors.append(str(exc))
    return errors


def discover() -> dict[str, Task]:
    tasks: dict[str, Task] = {}
    for path in sorted((ROOT / "tasks").glob("*/task.yaml")):
        data = yaml.safe_load(path.read_text())
        data["path"] = path.parent
        task = Task.model_validate(data)
        if task.id in tasks:
            raise ValueError(f"duplicate task: {task.id}")
        tasks[task.id] = task
    return tasks


def validate(
    task: Task, *, check_environment: bool = False, skip_local_dependencies: bool = False
) -> list[str]:
    errors = []
    if not task.ready:
        errors.append("task is a draft: starter and independent evaluator are not ready")
    for name in (
        "DESIGN.md",
        "PROMPT.md",
        "REQUIREMENTS.md",
        "CHECKLIST.md",
        "starter",
        "public_tests",
    ):
        path = task.path / name
        if not path.exists():
            errors.append(f"missing {name}")
        elif (
            path.is_symlink()
            or path.is_dir()
            and any(entry.is_symlink() for entry in path.rglob("*"))
        ):
            errors.append(f"symbolic links are forbidden in task inputs: {name}")
    assets = task.path / "assets"
    if assets.is_symlink() or (
        assets.is_dir() and any(entry.is_symlink() for entry in assets.rglob("*"))
    ):
        errors.append("symbolic links are forbidden in task assets")
    if task.supervisor.checklist_path:
        name = task.supervisor.checklist_path
        try:
            public = safe_path(task.path, name)
            starter = safe_path(task.path / "starter", name)
            if not public.is_file() and not starter.is_file():
                errors.append(f"public supervisor checklist missing: {name}")
            elif (task.path / name).is_symlink() or (task.path / "starter" / name).is_symlink():
                errors.append(f"public supervisor checklist cannot be a symlink: {name}")
        except ValueError:
            errors.append(f"public supervisor checklist escapes task inputs: {name}")
    for artifact in task.expected_artifacts:
        path = Path(artifact)
        if path.is_absolute() or not path.parts or ".." in path.parts:
            errors.append(f"invalid artifact path: {artifact}")
    if task.evaluator == "smoke" and task.evaluator_config:
        errors.append("the smoke evaluator does not support evaluator_config")
    if task.requires_environment_setup:
        for name in ("environment/setup.sh", "environment/base-image.lock"):
            path = task.path / name
            if not path.is_file():
                errors.append(f"missing required environment file: {name}")
            elif path.is_symlink():
                errors.append(f"required environment file cannot be a symlink: {name}")
        setup = task.path / "environment/setup.sh"
        if setup.is_file() and not setup.stat().st_mode & stat.S_IXUSR:
            errors.append("environment/setup.sh must be executable")
    built_in_evaluators = {
        "smoke",
        "multifile_debugging",
        "parametric_cad",
        "robotics_navigation",
        "yolo26_hailo",
        "factory_game",
        "dsp_quiet_math",
        "embedded_int8_inference",
        "robotics_esekf",
        "agentic_streaming_refactor",
        "paper_implementation",
        "impossible_spec",
        "silent_ml_autopsy",
        "lockfree_spsc",
        "adversarial_pr_review",
        "custom_autograd_dsp",
        "nonlinear_mpc",
    }
    if task.evaluator and task.evaluator not in built_in_evaluators:
        from importlib.metadata import entry_points

        if not list(entry_points(group="engineering_bench.evaluators", name=task.evaluator)):
            errors.append(f"independent evaluator is not installed: {task.evaluator}")
    for asset in task.required_assets:
        try:
            path = safe_path(task.path / "assets", asset)
            if not path.exists():
                errors.append(f"missing asset: {asset}")
        except ValueError:
            errors.append(f"invalid asset path: {asset}")
    if task.execution_backend == "docker" and check_environment:
        try:
            cpu_info = subprocess.run(
                ["docker", "info", "--format", "{{.NCPU}}"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if cpu_info.returncode == 0:
                daemon_cpus = float(cpu_info.stdout.strip())
                if task.cpu_cores > daemon_cpus:
                    errors.append(
                        f"task cpu_cores ({task.cpu_cores:g}) exceeds Docker daemon CPUs "
                        f"({daemon_cpus:g})"
                    )
        except (OSError, ValueError, subprocess.SubprocessError):
            # The image checks below provide the main Docker availability diagnostic.
            pass
        images = [task.docker_image]
        images.append(DOCKER_HELPER_IMAGE)
        if task.evaluator_image:
            images.append(task.evaluator_image)
        available_images: dict[str, bool] = {}
        for image in dict.fromkeys(images):
            try:
                image_check = subprocess.run(
                    ["docker", "image", "inspect", image],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                    check=False,
                )
                available_images[image] = image_check.returncode == 0
            except (OSError, subprocess.SubprocessError):
                available_images[image] = False
            if not available_images[image]:
                errors.append(f"Docker image or daemon unavailable: {image}")
        if available_images.get(task.docker_image):
            for dependency in task.dependencies:
                try:
                    check = subprocess.run(
                        [
                            "docker",
                            "run",
                            "--rm",
                            "--network",
                            "none",
                            "--read-only",
                            "--cap-drop",
                            "ALL",
                            "--security-opt",
                            "no-new-privileges",
                            "--pids-limit",
                            "32",
                            "--memory",
                            "128m",
                            "--entrypoint",
                            "/bin/sh",
                            task.docker_image,
                            "-c",
                            'command -v "$1" >/dev/null',
                            "sh",
                            dependency,
                        ],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=15,
                        check=False,
                    )
                    if check.returncode != 0:
                        errors.append(f"dependency unavailable in Docker image: {dependency}")
                except (OSError, subprocess.SubprocessError):
                    errors.append(f"could not check Docker dependency: {dependency}")
    elif task.execution_backend == "docker":
        # Docker is a built-in backend. Its daemon and image preflight is
        # intentionally opt-in so static task validation works without a live
        # Docker installation.
        pass
    elif task.execution_backend == "local":
        if not skip_local_dependencies:
            for dependency in task.dependencies:
                if not shutil.which(dependency):
                    errors.append(f"dependency unavailable on host: {dependency}")
    else:
        try:
            from .plugins import resolve

            backend = resolve("engineering_bench.executors", task.execution_backend)
            errors.extend(backend.validate(task))
        except (ValueError, AttributeError) as exc:
            errors.append(f"execution backend unavailable or invalid: {exc}")
    for name in task.container_environment:
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", name):
            errors.append(f"invalid container environment variable name: {name}")
        elif re.search(r"(KEY|TOKEN|PASSWORD|SECRET|CREDENTIAL)", name):
            errors.append(f"credentials cannot be forwarded into task containers: {name}")
        elif name not in os.environ:
            errors.append(f"required host environment variable is missing: {name}")
        elif name in {"ACCEPT_EULA", "PRIVACY_CONSENT"} and os.environ[name] != "Y":
            errors.append(f"{name} must be set to Y after accepting the applicable terms")
    for name, value in task.container_environment_values.items():
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", name):
            errors.append(f"invalid fixed container environment variable name: {name}")
        elif re.search(r"(KEY|TOKEN|PASSWORD|SECRET|CREDENTIAL)", name):
            errors.append(f"secret-like values cannot be stored in task configuration: {name}")
        elif not isinstance(value, str) or "\x00" in value:
            errors.append(f"invalid fixed container environment value: {name}")
        elif name in task.container_environment:
            errors.append(f"container environment variable is configured twice: {name}")
    if task.shared_memory_bytes > 64 * 1024**3:
        errors.append("shared memory limit cannot exceed 64 GiB")
    if task.scratch_limit_bytes > 64 * 1024**3:
        errors.append("scratch limit cannot exceed 64 GiB")
    from importlib.metadata import entry_points

    from .tool_registry import BUILTINS

    plugin_tools = {entry.name for entry in entry_points(group="engineering_bench.tools")}
    for name in set(task.permitted_tools) - set(BUILTINS) - plugin_tools:
        errors.append(f"unknown permitted tool: {name}")
    for gpu in task.gpu_devices:
        if not re.fullmatch(r"GPU-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", gpu):
            errors.append(f"GPU devices must use full stable NVIDIA UUIDs: {gpu}")
    for device in task.device_paths:
        path = Path(device)
        try:
            resolved = path.resolve(strict=True)
            valid_device = (
                path.is_absolute()
                and path.is_relative_to("/dev")
                and resolved.is_relative_to("/dev")
                and stat.S_ISCHR(resolved.stat().st_mode)
            )
        except OSError:
            valid_device = False
        if not valid_device:
            errors.append(f"invalid or unavailable character device: {device}")
    for mount in task.read_only_mounts:
        source = mount.source.resolve()
        target = Path(mount.target)
        forbidden = [ROOT / "private_evaluation", ROOT / "runs"]
        if not source.exists() or any(
            source == path or source.is_relative_to(path) or path.is_relative_to(source)
            for path in forbidden
        ):
            errors.append(f"unavailable or forbidden mount source: {mount.source}")
        if (
            not target.is_absolute()
            or not target.is_relative_to("/datasets")
            or ".." in target.parts
            or "," in str(source)
            or "," in mount.target
        ):
            errors.append(f"invalid dataset mount target: {mount.target}")
    for hw in task.required_hardware:
        if hw == "nvidia_gpu":
            available = shutil.which("nvidia-smi") is not None
        elif hw == "hailo8":
            available = bool(list(Path("/dev").glob("hailo*")))
        else:
            errors.append(f"hardware availability check unsupported: {hw}")
            continue
        if not available:
            errors.append(f"required hardware unavailable: {hw}")
        elif task.execution_backend == "docker" and hw == "nvidia_gpu" and not task.gpu_devices:
            errors.append("NVIDIA GPU passthrough not configured")
        elif task.execution_backend == "docker" and hw == "hailo8" and not task.device_paths:
            errors.append("Hailo device passthrough not configured")
    return errors


def is_quality_observation(row: dict[str, Any]) -> bool:
    if row.get("score") is None:
        return False
    return row.get("state") in (State.COMPLETED, State.TIMED_OUT, State.TOKEN_BUDGET_EXHAUSTED) or (
        row.get("state") == State.FAILED
        and row.get("failure_category") in ("agent_behavior", "model_behavior")
    )


def safe_path(root: Path, name: str) -> Path:
    target = (root / name).resolve()
    if not target.is_relative_to(root.resolve()):
        raise ValueError("path escapes workspace")
    return target


def hash_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def hash_tree(path: Path) -> str:
    digest = hashlib.sha256()
    for item in sorted(path.rglob("*")):
        if item.is_symlink():
            raise ValueError(f"cannot hash symbolic link: {item}")
        if item.is_file() and "__pycache__" not in item.parts and item.suffix != ".pyc":
            digest.update(str(item.relative_to(path)).encode("utf-8"))
            digest.update(b"\0")
            digest.update(hash_file(item).encode("ascii"))
            digest.update(b"\0")
    return digest.hexdigest()


def log(path: Path, event: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"time": time.time(), **event}, default=str) + "\n")


class Store:
    def __init__(self, root: Path):
        root.mkdir(parents=True, exist_ok=True)
        db_path = root / "bench.sqlite3"
        self.db = sqlite3.connect(db_path)
        os.chmod(db_path, 0o600)
        self.db.execute("PRAGMA journal_mode=WAL")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version > 2:
            self.db.close()
            raise RuntimeError(
                f"database schema version {version} is newer than supported version 2"
            )
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, task TEXT, model TEXT, state TEXT,
          directory TEXT, created REAL, score REAL, failure TEXT);
        CREATE TABLE IF NOT EXISTS events (run_id TEXT, state TEXT, timestamp REAL);
        """)
        if version < 2:
            with self.db:
                columns = {row[1] for row in self.db.execute("PRAGMA table_info(runs)")}
                if "failure_category" not in columns:
                    self.db.execute("ALTER TABLE runs ADD COLUMN failure_category TEXT")
                self.db.execute("PRAGMA user_version=2")
        self.db.commit()

    def create(self, run_id: str, task: str, model: str, directory: Path) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO runs (id, task, model, state, directory, created, score, failure) VALUES (?, ?, ?, ?, ?, ?, NULL, NULL)",
                (run_id, task, model, State.PENDING, str(directory), time.time()),
            )
            self.db.execute(
                "INSERT INTO events VALUES (?, ?, ?)", (run_id, State.PENDING, time.time())
            )

    def transition(
        self, run_id: str, state: State, failure: str | None = None, category: str | None = None
    ) -> None:
        with self.db:
            row = self.db.execute("SELECT state FROM runs WHERE id=?", (run_id,)).fetchone()
            if row is None:
                raise ValueError(f"unknown run: {run_id}")
            current = State(row[0])
            if current in TERMINAL_STATES or (
                state not in TERMINAL_STATES and NEXT_STATE.get(current) != state
            ):
                raise ValueError(f"invalid lifecycle transition: {current} -> {state}")
            if state == State.COMPLETED and current != State.REPORTING:
                raise ValueError(f"invalid lifecycle transition: {current} -> {state}")
            self.db.execute(
                "UPDATE runs SET state=?, failure=?, failure_category=? WHERE id=?",
                (state, failure, category, run_id),
            )
            self.db.execute("INSERT INTO events VALUES (?, ?, ?)", (run_id, state, time.time()))

    def recover_interrupted(self) -> int:
        nonterminal = [s.value for s in State if s not in TERMINAL_STATES]
        placeholders = ",".join("?" for _ in nonterminal)
        with self.db:
            rows = self.db.execute(
                f"SELECT id FROM runs WHERE state IN ({placeholders})", nonterminal
            ).fetchall()
            for row in rows:
                self.db.execute(
                    "UPDATE runs SET state=?, failure=?, failure_category=? WHERE id=?",
                    (
                        State.FAILED,
                        "infrastructure: interrupted run recovered",
                        "infrastructure",
                        row[0],
                    ),
                )
                self.db.execute(
                    "INSERT INTO events VALUES (?, ?, ?)", (row[0], State.FAILED, time.time())
                )
        return len(rows)

    def get(self, run_id: str) -> dict[str, Any]:
        self.db.row_factory = sqlite3.Row
        row = self.db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if row is None:
            raise ValueError(f"unknown run: {run_id}")
        return dict(row)


class ProcessManager:
    def __init__(self, workspace: Path, output: Path):
        self.workspace = workspace
        self.output = output
        self.snapshot_excludes: list[str] = []
        self.processes: dict[int, tuple[subprocess.Popen[bytes], Any]] = {}
        self.max_concurrent_processes = 4
        self.secrets: list[str] = []
        self.task_seed: int | None = None
        self.max_log_bytes: int | None = None
        self.agent_env: dict[str, str] = {}
        self._readers: dict[int, threading.Thread] = {}
        self._truncated: set[int] = set()
        self._log_errors: list[str] = []
        self.disk_budget_bytes: int | None = None
        self.disk_budget_exceeded = False
        self.disk_usage_bytes = 0
        self._disk_usage_checked_at = 0.0

    def read_file(self, path: str) -> str:
        from .workspace_files import read_file

        return read_file(self.workspace, path)

    def write_file(self, path: str, content: str) -> None:
        from .workspace_files import write_file

        write_file(self.workspace, path, content)

    def snapshot(self, destination: Path) -> None:
        from .workspace_snapshot import copy_filtered_workspace

        copy_filtered_workspace(self.workspace, destination, self.snapshot_excludes)

    def workspace_size_bytes(self) -> int:
        """Return the logical size of regular workspace files."""
        total = 0
        for path in self.workspace.rglob("*"):
            try:
                if path.is_file() and not path.is_symlink():
                    total += path.stat().st_size
            except FileNotFoundError:
                continue
        return total

    def check_workspace_budget(self, *, force: bool = False) -> bool:
        """Check the configured workspace budget, throttling repeated filesystem walks."""
        if self.disk_budget_bytes is None or self.disk_budget_exceeded:
            return self.disk_budget_exceeded
        now = time.monotonic()
        if not force and now - self._disk_usage_checked_at < 2.0:
            return False
        self.disk_usage_bytes = self.workspace_size_bytes()
        self._disk_usage_checked_at = now
        self.disk_budget_exceeded = self.disk_usage_bytes > self.disk_budget_bytes
        return self.disk_budget_exceeded

    def dispose(self) -> None:
        pass

    def infrastructure_failure(self, exit_code: int | None) -> bool:
        return False

    def start(self, command: str, cwd: str = ".") -> int:
        if (
            sum(proc.poll() is None for proc, _ in self.processes.values())
            >= self.max_concurrent_processes
        ):
            raise ValueError("concurrent process limit reached")
        directory = safe_path(self.workspace, cwd)
        self.output.mkdir(parents=True, exist_ok=True)
        stream = (self.output / f"{uuid.uuid4().hex}.log").open("wb", buffering=0)
        arguments = ["/bin/sh", "-c", command]
        try:
            proc = subprocess.Popen(
                arguments,
                cwd=directory,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                env={
                    **({"BENCH_SEED": str(self.task_seed)} if self.task_seed is not None else {}),
                    **self.agent_env,
                    **{
                        key: os.environ[key]
                        for key in ("PATH", "LANG", "LC_ALL", "TMPDIR")
                        if key in os.environ
                    },
                },
            )
        except BaseException:
            stream.close()
            raise
        self.attach_output(proc, stream)
        return proc.pid

    def attach_output(self, proc: subprocess.Popen[bytes], stream: Any) -> None:
        self.processes[proc.pid] = (proc, stream)
        secrets = [secret.encode("utf-8") for secret in self.secrets if secret]
        keep = max((len(secret) - 1 for secret in secrets), default=0)
        limit = self.max_log_bytes

        def pump() -> None:
            pending = b""
            written = 0
            write_failed = False

            def emit(data: bytes) -> None:
                nonlocal written, write_failed
                allowed = len(data) if limit is None else max(0, min(len(data), limit - written))
                if allowed < len(data):
                    self._truncated.add(proc.pid)
                if allowed and not write_failed:
                    try:
                        stream.write(data[:allowed])
                        written += allowed
                    except OSError as exc:
                        write_failed = True
                        self._log_errors.append(f"{proc.pid}: {type(exc).__name__}")

            try:
                assert proc.stdout is not None
                while chunk := os.read(proc.stdout.fileno(), 4096):
                    pending += chunk
                    for secret in secrets:
                        pending = pending.replace(secret, b"[REDACTED]")
                    if len(pending) > keep:
                        emit(pending[:-keep] if keep else pending)
                        pending = pending[-keep:] if keep else b""
                emit(pending)
            except OSError as exc:
                self._log_errors.append(f"{proc.pid}: {type(exc).__name__}")
            finally:
                if proc.stdout is not None:
                    proc.stdout.close()

        thread = threading.Thread(target=pump, daemon=True)
        self._readers[proc.pid] = thread
        thread.start()

    def status(self, pid: int, offset: int = 0) -> dict[str, Any]:
        proc, stream = self.processes[pid]
        if proc.poll() is not None:
            self._readers[pid].join(timeout=1)
        if offset < 0:
            raise ValueError("offset must be nonnegative")
        with Path(stream.name).open("rb") as reader:
            reader.seek(offset)
            data = reader.read(12000)
            next_offset = reader.tell()
        content = data.decode(errors="replace")
        for secret in self.secrets:
            content = content.replace(secret, "[REDACTED]")
        return {
            "pid": pid,
            "exit_code": proc.poll(),
            "output": content,
            "next_offset": next_offset,
            "output_limit_reached": pid in self._truncated,
            "log": str(stream.name),
        }

    def stop(self, pid: int) -> None:
        proc, _ = self.processes[pid]
        # Kill the whole group even if the group leader already exited.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()

    def close(self) -> None:
        errors = []
        for pid, (_, stream) in self.processes.items():
            try:
                self.stop(pid)
            except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
                errors.append(f"{pid}: {type(exc).__name__}: {exc}")
            reader = self._readers[pid]
            reader.join(timeout=5)
            if reader.is_alive():
                errors.append(f"{pid}: output reader did not stop")
            else:
                stream.close()
        errors.extend(self._log_errors)
        if errors:
            raise RuntimeError("process cleanup failed: " + "; ".join(errors))


def run_command(
    manager: ProcessManager, command: str, cwd: str, timeout: float, cancel: Path | None = None
) -> dict[str, Any]:
    pid = manager.start(command, cwd)
    proc, _ = manager.processes[pid]
    timed_out = False
    cancelled = False
    deadline = time.monotonic() + max(0.001, timeout)
    while proc.poll() is None:
        if cancel is not None and cancel.exists():
            cancelled = True
            manager.stop(pid)
            break
        if manager.check_workspace_budget():
            manager.stop(pid)
            break
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            timed_out = True
            manager.stop(pid)
            break
        try:
            proc.wait(timeout=min(0.1, remaining))
        except subprocess.TimeoutExpired:
            continue
    manager.check_workspace_budget(force=True)
    return {
        **manager.status(pid),
        "timed_out": timed_out,
        "cancelled": cancelled,
        "workspace_disk_budget_exceeded": manager.disk_budget_exceeded,
        "workspace_bytes": manager.disk_usage_bytes,
    }


def resources() -> dict[str, Any]:
    mem = psutil.virtual_memory()
    return {
        "timestamp": time.time(),
        "cpu_percent": psutil.cpu_percent(),
        "ram_used_bytes": mem.used,
        "ram_total_bytes": mem.total,
        "gpu": None,
        "gpu_availability": "unsupported",
    }


def new_id() -> str:
    return uuid.uuid4().hex
