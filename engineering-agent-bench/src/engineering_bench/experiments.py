"""Sequential experiment batches; interrupted conversations are restarted, not resumed."""

from __future__ import annotations

import csv
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean, median, stdev
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .agents import Agent
from .core import ROOT, Model, State, Store, discover, is_quality_observation, new_id
from .gpu import energy_joules
from .runner import run
from .scheduler import ExclusiveScheduler
from .supervisor_config import SupervisorConfig


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["capability", "productivity"] = "capability"
    max_generated_tokens: int | None = Field(default=None, gt=0)
    max_wall_time_seconds: int | None = Field(default=None, gt=0)
    max_tool_calls: int | None = Field(default=None, gt=0)
    max_input_bytes: int | None = Field(default=None, gt=0)
    max_inference_requests: int | None = Field(default=None, gt=0)


def default_dimension() -> list[int | None]:
    return [None]


class Experiment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    agent: str = "native"
    supervisor: SupervisorConfig | str | None = None
    models: list[str] = Field(min_length=1)
    tasks: list[str] = Field(min_length=1)
    repetitions: int = Field(default=1, gt=0, le=1000)
    backend: str = Field(default="docker", pattern=r"^[a-zA-Z0-9_-]+$")
    seeds: list[int | None] = Field(default_factory=default_dimension, min_length=1)
    context_lengths: list[int | None] = Field(default_factory=default_dimension, min_length=1)
    profile: Profile = Field(default_factory=Profile)
    max_run_retries: int = Field(default=0, ge=0, le=5)
    max_concurrent_runs: int = Field(default=1, ge=1, le=32)
    allow_shared_hardware: bool = False

    @model_validator(mode="after")
    def validate_concurrency(self) -> Experiment:
        if self.max_concurrent_runs > 1 and not self.allow_shared_hardware:
            raise ValueError("concurrent runs require allow_shared_hardware: true")
        return self


def _save(path: Path, data: dict[str, Any]) -> None:
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2))
    os.replace(temp, path)


def create(config_path: Path, output: Path) -> str:
    config = Experiment.model_validate(yaml.safe_load(config_path.read_text()))
    known = discover()
    agent_config(config.agent)
    if config.supervisor is not None:
        supervisor_config(config.supervisor)
    for task in config.tasks:
        if task not in known:
            raise ValueError(f"unknown task: {task}")
    for model in config.models:
        definition = model_config(model)
        if (
            any(seed is not None for seed in config.seeds)
            and definition.backend == "openai"
            and "seed" not in definition.capabilities
        ):
            raise ValueError(f"model {model} does not declare seed support")
        if any(
            length is not None and (length <= 0 or length > definition.context_window_tokens)
            for length in config.context_lengths
        ):
            raise ValueError(f"requested context length is invalid for model {model}")
    experiment_id = new_id()
    folder = output / "experiments" / experiment_id
    folder.mkdir(parents=True)
    runs: list[dict[str, Any]] = [
        {
            "model": model,
            "agent": config.agent,
            "task": task,
            "repetition": repetition,
            "seed": seed,
            "context_length": context_length,
            "run_id": None,
            "state": "PENDING",
            "attempts": [],
        }
        for repetition in range(config.repetitions)
        for seed in config.seeds
        for context_length in config.context_lengths
        for task in config.tasks
        for model in config.models
    ]
    _save(
        folder / "experiment.json",
        {"id": experiment_id, "config": config.model_dump(), "runs": runs},
    )
    return experiment_id


def supervisor_config(value: str | dict[str, Any] | SupervisorConfig) -> SupervisorConfig:
    if isinstance(value, SupervisorConfig):
        return value
    if isinstance(value, dict):
        return SupervisorConfig.model_validate(value)
    path = Path(value)
    if len(path.parts) == 1 and not path.suffix:
        if any(
            c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
            for c in value
        ):
            raise ValueError("invalid supervisor identifier")
        path = ROOT / "configs/supervisors" / f"{value}.yaml"
    return SupervisorConfig.model_validate(yaml.safe_load(path.read_text()))


def agent_config(name: str) -> Agent:
    if not name or any(
        c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in name
    ):
        raise ValueError("invalid agent identifier")
    path = ROOT / "configs" / "agents" / f"{name}.yaml"
    return Agent.model_validate(yaml.safe_load(path.read_text()))


def model_config(name: str) -> Model:
    if not name or any(
        c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in name
    ):
        raise ValueError("invalid model identifier")
    path = ROOT / "configs" / "models" / f"{name}.yaml"
    return Model.model_validate(yaml.safe_load(path.read_text()))


def load(experiment_id: str, output: Path) -> dict[str, Any]:
    if len(experiment_id) != 32 or any(c not in "0123456789abcdef" for c in experiment_id):
        raise ValueError("invalid experiment ID")
    return json.loads((output / "experiments" / experiment_id / "experiment.json").read_text())


def resume(experiment_id: str, output: Path) -> dict[str, Any]:
    # Prevent concurrent resumes of the same batch from overwriting each other's state.
    load(experiment_id, output)
    scheduler = ExclusiveScheduler(output / "experiments" / experiment_id)
    scheduler.acquire()
    try:
        marker = output / "experiments" / experiment_id / "cancel.request"
        marker.unlink(missing_ok=True)
        return _resume(experiment_id, output)
    finally:
        scheduler.release()


def _resume(experiment_id: str, output: Path) -> dict[str, Any]:
    data = load(experiment_id, output)
    path = output / "experiments" / experiment_id / "experiment.json"
    marker = path.parent / "cancel.request"
    tasks = discover()
    workers = data["config"].get("max_concurrent_runs", 1)
    shared = workers > 1
    lock = threading.Lock()
    batch_gate = ExclusiveScheduler(output / ".batch-gate")
    batch_gate.acquire()
    root_shared: ExclusiveScheduler | None = None
    try:
        if shared:
            # Reap stale resources exactly once before any worker takes a shared lock.
            from .docker_volume import cleanup_orphans

            root_exclusive = ExclusiveScheduler(output)
            root_exclusive.acquire()
            try:
                cleanup_orphans(output)
                store = Store(output)
                try:
                    store.recover_interrupted()
                finally:
                    store.db.close()
            finally:
                root_exclusive.release()
            root_shared = ExclusiveScheduler(output, shared=True)
            root_shared.acquire()

        def process_item(item: dict[str, Any]) -> None:
            if marker.exists() or item["state"] == State.COMPLETED:
                return
            if item["state"] == State.RUNNING and item.get("run_id"):
                store = Store(output)
                try:
                    previous = store.get(item["run_id"])
                finally:
                    store.db.close()
                if previous["state"] == State.COMPLETED:
                    with lock:
                        item["state"] = State.COMPLETED
                        _save(path, data)
                    return
            max_attempts = 1 + data["config"].get("max_run_retries", 0)
            if item["state"] in (State.CANCELLED, State.RUNNING):
                max_attempts = max(max_attempts, len(item.get("attempts", [])) + 1)
            while len(item.get("attempts", [])) < max_attempts and not marker.exists():
                with lock:
                    item["state"] = "RUNNING"
                    _save(path, data)
                backend = data["config"]["backend"]
                overrides: dict[str, Any] = {
                    "execution_backend": backend,
                    "random_seed": item.get("seed"),
                }
                supervisor_value = data["config"].get("supervisor")
                if supervisor_value is not None:
                    overrides["supervisor"] = supervisor_config(supervisor_value)
                profile = data["config"].get("profile", {})
                overrides["benchmark_mode"] = profile.get("mode", "capability")
                for key, target in (
                    ("max_generated_tokens", "max_generated_tokens"),
                    ("max_wall_time_seconds", "timeout_seconds"),
                    ("max_tool_calls", "max_tool_calls"),
                    ("max_input_bytes", "max_input_bytes"),
                    ("max_inference_requests", "max_inference_requests"),
                ):
                    if profile.get(key) is not None:
                        overrides[target] = profile[key]
                definition = tasks[item["task"]].model_copy(update=overrides)
                model = model_config(item["model"])
                model_updates: dict[str, Any] = {}
                if item.get("seed") is not None and model.backend == "openai":
                    model_updates["seed"] = item["seed"]
                if item.get("context_length") is not None:
                    model_updates["context_window_tokens"] = item["context_length"]
                model = model.model_copy(update=model_updates)

                def created(run_id: str) -> None:
                    with lock:
                        item["run_id"] = run_id
                        _save(path, data)
                    if marker.exists():
                        (output / run_id / "cancel.request").touch()

                try:
                    run_id, state = run(
                        definition,
                        model,
                        output,
                        on_created=created,
                        agent=agent_config(data["config"].get("agent", "native")),
                        shared_hardware=shared,
                        recovery=not shared,
                        cancel_marker=marker,
                    )
                except RuntimeError:
                    if not marker.exists():
                        raise
                    with lock:
                        item["state"] = State.CANCELLED
                        _save(path, data)
                    return
                with lock:
                    item.setdefault("attempts", []).append({"run_id": run_id, "state": state})
                    item.update(run_id=run_id, state=state)
                    _save(path, data)
                if state not in (State.FAILED, State.EVALUATION_FAILED):
                    break

        if shared:
            with ThreadPoolExecutor(max_workers=workers) as executor:
                list(executor.map(process_item, data["runs"]))
        else:
            for item in data["runs"]:
                process_item(item)
        return data
    finally:
        if root_shared:
            root_shared.release()
        batch_gate.release()


def cancel(experiment_id: str, output: Path) -> None:
    data = load(experiment_id, output)
    marker = output / "experiments" / experiment_id / "cancel.request"
    marker.touch()
    # Re-read after creating the marker to close the race with run creation.
    data = load(experiment_id, output)
    for item in data["runs"]:
        if item["state"] == "RUNNING" and item.get("run_id"):
            (output / item["run_id"] / "cancel.request").touch()


def operational_metrics(folder: Path | None) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    resolved: dict[str, Any] = {}
    environment: dict[str, Any] = {}
    readings: dict[str, list[dict[str, Any]]] = {}
    if folder is not None:
        try:
            summary = json.loads((folder / "metrics/summary.json").read_text())
        except (OSError, ValueError):
            pass
        try:
            resolved = yaml.safe_load((folder / "resolved_config.yaml").read_text()) or {}
            environment = json.loads((folder / "environment.json").read_text())
        except (OSError, ValueError, yaml.YAMLError):
            pass
        try:
            for line in (folder / "metrics/gpu_resources.jsonl").read_text().splitlines():
                reading = json.loads(line)
                if reading.get("available") and reading.get("device_id"):
                    readings.setdefault(reading["device_id"], []).append(reading)
        except (OSError, ValueError):
            readings = {}
    memory = [
        r["vram_used_mib"]
        for group in readings.values()
        for r in group
        if r.get("vram_used_mib") is not None
    ]
    energies = [
        energy_joules(
            [(r["timestamp"], r["power_w"]) for r in group if r.get("power_w") is not None]
        )
        for group in readings.values()
    ]
    return {
        "quantization": resolved.get("model", {}).get("quantization"),
        "profile": resolved.get("task", {}).get("benchmark_mode"),
        "hardware": ", ".join(
            sorted(
                str(device["device_id"])
                for device in environment.get("hardware_inventory", [])
                if device.get("available") and device.get("device_id")
            )
        )
        or None,
        "generated_tokens": summary.get("generated_tokens"),
        "token_source": summary.get("token_source"),
        "agent_wall_seconds": summary.get("agent_wall_seconds"),
        "inference_seconds": summary.get("inference_seconds"),
        "tool_calls": summary.get("tool_calls"),
        "supervisor_mode": summary.get(
            "supervisor_mode", resolved.get("task", {}).get("supervisor", {}).get("mode")
        ),
        "supervisor_model": summary.get(
            "supervisor_model", resolved.get("task", {}).get("supervisor", {}).get("review_model")
        ),
        "supervisor_reprompts": summary.get("supervisor_reprompts"),
        "supervisor_input_tokens": summary.get("supervisor_input_tokens"),
        "supervisor_generated_tokens": summary.get("supervisor_generated_tokens"),
        "supervisor_token_source": summary.get("supervisor_token_source"),
        "supervisor_seconds": summary.get("supervisor_seconds"),
        "peak_device_vram_mib": max(memory) if memory else None,
        "device_energy_joules": sum(e for e in energies if e is not None)
        if energies and all(e is not None for e in energies)
        else None,
    }


def rows(experiment_id: str, output: Path) -> list[dict[str, Any]]:
    data = load(experiment_id, output)
    store = Store(output)
    result = []
    try:
        for item in data["runs"]:
            record = {key: value for key, value in item.items() if key != "attempts"}
            if item["run_id"]:
                run_record = store.get(item["run_id"])
                record.update(
                    score=run_record["score"],
                    failure=run_record["failure"],
                    failure_category=run_record["failure_category"],
                )
                try:
                    evaluated = json.loads(
                        (Path(run_record["directory"]) / "evaluation/scores.json").read_text()
                    )
                    record["acceptance_passed"] = evaluated.get("acceptance_passed")
                except (OSError, ValueError):
                    record["acceptance_passed"] = None
            else:
                record.update(
                    score=None, failure=None, failure_category=None, acceptance_passed=None
                )
            record.update(
                operational_metrics(Path(run_record["directory"]) if item["run_id"] else None)
            )
            result.append(record)
    finally:
        store.db.close()
    return result


def export(experiment_id: str, output: Path, destination: Path) -> None:
    data = rows(experiment_id, output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "model",
                "agent",
                "task",
                "repetition",
                "seed",
                "context_length",
                "run_id",
                "state",
                "score",
                "failure",
                "failure_category",
                "acceptance_passed",
                "quantization",
                "profile",
                "hardware",
                "generated_tokens",
                "token_source",
                "agent_wall_seconds",
                "inference_seconds",
                "tool_calls",
                "supervisor_mode",
                "supervisor_model",
                "supervisor_reprompts",
                "supervisor_input_tokens",
                "supervisor_generated_tokens",
                "supervisor_token_source",
                "supervisor_seconds",
                "peak_device_vram_mib",
                "device_energy_joules",
            ],
        )
        writer.writeheader()
        writer.writerows(data)


def mean_ratio(rows: list[dict[str, Any]], field: str, scale: float = 1) -> float | None:
    values = [
        float(row["score"]) * scale / float(row[field])
        for row in rows
        if row.get(field) is not None and float(row[field]) > 0
    ]
    return mean(values) if values else None


def leaderboard(data: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for model in sorted({row["model"] for row in data}):
        group = [row for row in data if row["model"] == model]
        valid = [row for row in group if is_quality_observation(row)]
        scores = [float(row["score"]) for row in valid]

        result.append(
            {
                "model": model,
                "agent": next((row.get("agent", "native") for row in group), "native"),
                "valid_observations": len(scores),
                "supervisor_configurations": sorted(
                    {
                        f"{row.get('supervisor_mode') or 'unavailable'}:{row.get('supervisor_model') or 'none'}"
                        for row in group
                    }
                ),
                "token_sources": sorted(
                    {row["token_source"] for row in valid if row.get("token_source") is not None}
                ),
                "mean": mean(scores) if scores else None,
                "median": median(scores) if scores else None,
                "stdev": stdev(scores) if len(scores) >= 2 else None,
                "mean_score_per_generated_token": mean_ratio(valid, "generated_tokens"),
                "mean_score_per_hour": mean_ratio(valid, "agent_wall_seconds", 3600),
                "mean_score_per_device_joule": mean_ratio(valid, "device_energy_joules"),
                "mean_score_per_peak_device_vram_mib": mean_ratio(valid, "peak_device_vram_mib"),
                "agent_finished": sum(row["state"] == State.COMPLETED for row in group),
                "verified_passed": sum(
                    row.get("acceptance_passed") is True and is_quality_observation(row)
                    for row in group
                ),
                "verified_evaluated": sum(
                    row.get("acceptance_passed") is not None and is_quality_observation(row)
                    for row in group
                ),
                "total": len(group),
            }
        )
    return result


def filtered_run_table(data: list[dict[str, Any]]) -> str:
    import html

    dimensions = (
        "model",
        "task",
        "quantization",
        "agent",
        "profile",
        "hardware",
        "supervisor_mode",
        "supervisor_model",
    )
    result = "<h2>Run records</h2><p>Filters apply to this table. Use plot legends to toggle chart traces.</p><div>"
    for dimension in dimensions:
        options = sorted({str(row.get(dimension) or "unavailable") for row in data})
        result += f'<label>{html.escape(dimension)} <select data-filter="{dimension}"><option value="">All</option>'
        result += "".join(
            f'<option value="{html.escape(value, quote=True)}">{html.escape(value)}</option>'
            for value in options
        )
        result += "</select></label> "
    columns = (
        *dimensions,
        "repetition",
        "seed",
        "context_length",
        "state",
        "score",
        "failure_category",
    )
    result += (
        "</div><table id='run-table'><thead><tr>"
        + "".join(f"<th>{html.escape(column)}</th>" for column in columns)
        + "</tr></thead><tbody>"
    )
    for row in data:
        attrs = " ".join(
            f'data-{dimension}="{html.escape(str(row.get(dimension) or "unavailable"), quote=True)}"'
            for dimension in dimensions
        )
        result += (
            f"<tr {attrs}>"
            + "".join(
                f"<td>{html.escape(str(row.get(column))) if row.get(column) is not None else 'unavailable'}</td>"
                for column in columns
            )
            + "</tr>"
        )
    result += "</tbody></table><script>document.querySelectorAll('[data-filter]').forEach(s=>s.addEventListener('change',()=>{document.querySelectorAll('#run-table tbody tr').forEach(r=>{r.hidden=[...document.querySelectorAll('[data-filter]')].some(f=>f.value&&r.dataset[f.dataset.filter]!==f.value)})}));</script>"
    return result


def make_report(experiment_id: str, output: Path) -> Path:
    import html

    from .visualizations import render

    data = rows(experiment_id, output)
    board = leaderboard(data)
    table = "<table><tr><th>Model</th><th>Agent</th><th>Valid scores</th><th>Mean</th><th>Median</th><th>Standard deviation</th><th>Agent finished / total</th><th>Acceptance passed / evaluated</th></tr>"
    for item in board:
        cells = [
            item["model"],
            item["agent"],
            item["valid_observations"],
            item["mean"],
            item["median"],
            item["stdev"],
            f"{item['agent_finished']} / {item['total']}",
            f"{item['verified_passed']} / {item['verified_evaluated']}",
        ]
        table += (
            "<tr>"
            + "".join(
                f"<td>{html.escape(str(value)) if value is not None else 'unavailable'}</td>"
                for value in cells
            )
            + "</tr>"
        )
    table += "</table>"
    report_path = output / "experiments" / experiment_id / "report.html"
    report_path.write_text(
        '<!doctype html><meta charset="utf-8"><title>Experiment report</title><h1>Experiment leaderboard</h1>'
        + table
        + "<p>Infrastructure failures are excluded from quality scores. Inspect the CSV for individual run states.</p>"
        + filtered_run_table(data)
        + render(data, output)
    )
    export(experiment_id, output, report_path.with_name("leaderboard.csv"))
    return report_path
