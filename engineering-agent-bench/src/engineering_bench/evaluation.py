"""Evaluator dispatch. Plugins are trusted; submission code must be sandboxed by them."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Literal, cast

from .core import ROOT, Task
from .plugins import resolve
from .scoring import Criterion, score


def evaluate(
    task: Task, snapshot: Path, directory: Path, secrets: list[str] | None = None
) -> dict[str, Any]:
    if task.evaluator == "smoke" and task.execution_backend == "docker":
        from .smoke_evaluator import evaluate as smoke_evaluate

        result = smoke_evaluate(
            snapshot, task.docker_image, directory / ".evaluation-resources.json"
        )
    elif task.evaluator == "smoke" and task.execution_backend == "local":
        # Only for trusted local submissions.
        evaluator = ROOT / "private_evaluation/00_smoke_test/evaluate.py"
        copy = directory / "evaluation/submission"
        shutil.copytree(snapshot, copy)
        completed = subprocess.run(
            [sys.executable, str(evaluator), str(copy)],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
            env={
                key: os.environ[key]
                for key in ("PATH", "LANG", "LC_ALL", "TMPDIR")
                if key in os.environ
            },
        )
        output = completed.stdout + completed.stderr
        for secret in secrets or []:
            output = output.replace(secret, "[REDACTED]")
        (directory / "evaluation/evaluator.log").write_text(output)
        if completed.returncode:
            raise RuntimeError("local evaluator failed; see evaluator.log")
        result = json.loads(completed.stdout)
    elif task.evaluator == "multifile_debugging":
        from .task_evaluators.debugging import evaluate as task_evaluate

        result = task_evaluate(task, snapshot, directory)
    elif task.evaluator == "parametric_cad":
        from .task_evaluators.cad import evaluate as task_evaluate

        result = task_evaluate(task, snapshot, directory)
    elif task.evaluator == "robotics_navigation":
        from .task_evaluators.robotics import evaluate as task_evaluate

        result = task_evaluate(task, snapshot, directory)
    elif task.evaluator == "yolo26_hailo":
        from .task_evaluators.yolo_hailo import evaluate as task_evaluate

        result = task_evaluate(task, snapshot, directory)
    elif task.evaluator == "factory_game":
        from .task_evaluators.factory_game import evaluate as task_evaluate

        result = task_evaluate(task, snapshot, directory)
    elif task.evaluator in {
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
    }:
        from .task_evaluators.advanced import evaluate as task_evaluate

        result = task_evaluate(task, snapshot, directory)
    elif task.evaluator:
        plugin = resolve("engineering_bench.evaluators", task.evaluator)
        result = plugin(task, snapshot, directory)
    else:
        raise ValueError("independent evaluator is not configured")
    if not isinstance(result, dict):
        raise TypeError("evaluator returned a non-object")
    if task.scoring_rubric:
        raw = result.get("criteria")
        if not isinstance(raw, list):
            raise ValueError("rubric requires evaluator criteria")
        by_id = {item.get("id"): item for item in raw if isinstance(item, dict)}
        if len(by_id) != len(raw) or set(by_id) != set(task.scoring_rubric):
            raise ValueError("evaluator criteria must match the scoring rubric exactly")
        criteria = []
        for criterion_id, rule in task.scoring_rubric.items():
            observed = by_id[criterion_id]
            status = observed.get("status")
            if status in ("unverified", "blocked"):
                raw_points: Any = 0
            elif status == "pass":
                raw_points = rule.max_points
            elif status == "fail":
                raw_points = 0
            elif status == "partial" and isinstance(observed.get("awarded_points"), (int, float)):
                raw_points = observed["awarded_points"]
            elif isinstance(observed.get("passed"), bool):
                raw_points = rule.max_points if observed["passed"] else 0
            else:
                raw_points = observed.get("awarded_points")
            if not isinstance(raw_points, (int, float)):
                raise TypeError(f"criterion {criterion_id} has no valid points")
            points = float(raw_points)
            if status in ("unverified", "blocked"):
                criterion_status = cast(
                    Literal["pass", "partial", "fail", "unverified", "blocked"], status
                )
            else:
                criterion_status = (
                    "fail" if points == 0 else "pass" if points == rule.max_points else "partial"
                )
            criteria.append(
                Criterion(
                    id=criterion_id,
                    description=rule.description,
                    weight=rule.weight,
                    max_points=rule.max_points,
                    awarded_points=points,
                    gate=rule.gate,
                    status=criterion_status,
                    measurements=observed.get("measurements", {}),
                    evidence=observed.get("evidence", []),
                    failure=observed.get("failure"),
                )
            )
        result = {**result, **score(criteria)}
    score_value = result.get("score") if isinstance(result, dict) else None
    if score_value is not None and (
        not isinstance(score_value, (int, float)) or not 0 <= score_value <= 100
    ):
        raise ValueError("evaluator returned an invalid normalized score")
    return result
