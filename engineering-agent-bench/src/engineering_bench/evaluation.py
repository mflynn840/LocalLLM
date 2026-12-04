"""Evaluator dispatch. Plugins are trusted; submission code must be sandboxed by them."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Literal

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
            points = observed.get("awarded_points")
            if points is None and isinstance(observed.get("passed"), bool):
                points = rule.max_points if observed["passed"] else 0
            if not isinstance(points, (int, float)):
                raise TypeError(f"criterion {criterion_id} has no valid points")
            status: Literal["pass", "partial", "fail"] = (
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
                    status=status,
                    measurements=observed.get("measurements", {}),
                    evidence=observed.get("evidence", []),
                    failure=observed.get("failure"),
                )
            )
        result = {**result, **score(criteria)}
    if (
        not isinstance(result, dict)
        or not isinstance(result.get("score"), (int, float))
        or not 0 <= result["score"] <= 100
    ):
        raise ValueError("evaluator returned an invalid normalized score")
    return result
