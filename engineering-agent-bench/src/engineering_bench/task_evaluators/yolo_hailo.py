"""Independent manifest checks and explicit hardware limits for YOLO/Hailo."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import yaml

from ..sandbox_eval import run_python_worker

WORKER = r"""import json,sys
request=json.load(sys.stdin)
sys.path.insert(0,"/submission/src")
values=[]
try:
    from detection.contracts import validate_split_manifests,summarize_latency,validate_coco_summary
    for case in request["cases"]:
        name=case["name"]; args=case["args"]
        try:
            if name=="splits" or name.startswith("splits_"): value=validate_split_manifests(args)
            elif name=="latency": value=summarize_latency(*args)
            elif name=="coco" or name=="coco_valid": value=validate_coco_summary(args)
            else: raise ValueError("unknown contract case")
            values.append({"name":name,"value":value})
        except Exception as exc:
            values.append({"name":name,"error":type(exc).__name__})
except Exception as exc:
    values=[{"name":case["name"],"error":type(exc).__name__} for case in request["cases"]]
print("BENCH_RESULT="+json.dumps({"values":values},allow_nan=False,separators=(",",":")))
"""

_DIGESTS = [f"{n:064x}" for n in range(1, 5)]
VALID_SPLITS = {
    "train": [{"image_id": 1, "sha256": _DIGESTS[0]}],
    "model_selection": [{"image_id": 2, "sha256": _DIGESTS[1]}],
    "calibration": [{"image_id": 3, "sha256": _DIGESTS[2]}],
    "final_validation": [{"image_id": 4, "sha256": _DIGESTS[3]}],
}
LEAKED_SPLITS = {
    **VALID_SPLITS,
    "final_validation": [{"image_id": 1, "sha256": _DIGESTS[0]}],
}
VALID_COCO = {
    "map50": 0.5,
    "map75": 0.4,
    "map50_95": 0.3,
    "ap_small": 0.2,
    "ap_medium": 0.4,
    "ap_large": 0.5,
    "precision": 0.7,
    "recall": 0.6,
    "per_class_ap": [{"class_id": class_id, "ap": 0.25} for class_id in range(80)],
}
CASES = [
    {"name": "splits_valid", "args": VALID_SPLITS},
    {"name": "splits_leaked", "args": LEAKED_SPLITS},
    {"name": "latency", "args": [[1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 2, 20]},
    {"name": "coco_valid", "args": VALID_COCO},
]

REQUIRED_FILES = [
    "src/detection/data/validation.py",
    "src/detection/data/partition.py",
    "src/detection/training/trainer.py",
    "src/detection/evaluation/coco_evaluator.py",
    "src/detection/export/onnx_export.py",
    "src/detection/hailo/compiler.py",
    "src/detection/backends/hailo_backend.py",
    "runtime/CMakeLists.txt",
    "runtime/src/main.cpp",
    "runtime/src/hailo_backend.cpp",
    "scripts/prepare_data.sh",
    "scripts/train.sh",
    "scripts/compile_hef.sh",
    ".github/workflows/ci.yaml",
    "uv.lock",
    "dvc.yaml",
]


def _criterion(
    criterion_id: str,
    passed: bool,
    max_points: int,
    failure: str,
    measurements: dict[str, Any] | None = None,
    *,
    status: str | None = None,
) -> dict[str, Any]:
    resolved = status or ("pass" if passed else "fail")
    return {
        "id": criterion_id,
        "max_points": max_points,
        "awarded_points": max_points if resolved == "pass" else 0,
        "status": resolved,
        "failure": None if resolved == "pass" else failure,
        "measurements": measurements or {},
    }


def _manifest_audit(root: Path) -> tuple[bool, dict[str, Any]]:
    try:
        report = json.loads((root / "artifacts/manifests/splits.json").read_text())
    except (OSError, json.JSONDecodeError):
        return False, {"reason": "split manifest file is missing or invalid JSON"}
    if not isinstance(report, dict):
        return False, {"reason": "split manifest must be a JSON object"}
    roles = ("train", "model_selection", "calibration", "final_validation")
    seen_ids: dict[str, str] = {}
    seen_hashes: dict[str, str] = {}
    errors = []
    counts = {}
    for role in roles:
        rows = report.get(role)
        if not isinstance(rows, list) or not rows:
            errors.append(f"{role} is missing or empty")
            continue
        counts[role] = len(rows)
        role_ids: set[str] = set()
        role_hashes: set[str] = set()
        for row in rows:
            if not isinstance(row, dict):
                errors.append(f"{role} contains a non-object record")
                continue
            image_id, digest = row.get("image_id"), row.get("sha256")
            if not isinstance(image_id, (str, int)) or not str(image_id):
                errors.append(f"{role} contains an invalid image ID")
                continue
            if (
                not isinstance(digest, str)
                or len(digest) != 64
                or any(c not in "0123456789abcdef" for c in digest)
            ):
                errors.append(f"{role} contains an invalid SHA-256")
                continue
            stable_id = str(image_id)
            if stable_id in role_ids or digest in role_hashes:
                errors.append(f"{role} contains duplicates")
            if stable_id in seen_ids or digest in seen_hashes:
                errors.append(
                    f"{role} overlaps {seen_ids.get(stable_id) or seen_hashes.get(digest)}"
                )
            role_ids.add(stable_id)
            role_hashes.add(digest)
            seen_ids[stable_id] = role
            seen_hashes[digest] = role
    return not errors, {"counts": counts, "errors": errors}


def _accuracy_audit(root: Path) -> tuple[bool, dict[str, Any]]:
    try:
        report = json.loads((root / "reports/accuracy/coco_metrics.json").read_text())
    except (OSError, json.JSONDecodeError):
        return False, {"reason": "COCO metric report is missing or invalid JSON"}
    if not isinstance(report, dict):
        return False, {"reason": "COCO metric report must be a JSON object"}
    fields = (
        "map50",
        "map75",
        "map50_95",
        "ap_small",
        "ap_medium",
        "ap_large",
        "precision",
        "recall",
    )
    errors = []
    for field in fields:
        value = report.get(field)
        if not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
            errors.append(f"{field} must be within [0,1]")
    classes = report.get("per_class_ap")
    if not isinstance(classes, list) or len(classes) != 80:
        errors.append("per_class_ap must contain 80 records")
    else:
        ids = [row.get("class_id") for row in classes if isinstance(row, dict)]
        if len(ids) != 80 or set(ids) != set(range(80)):
            errors.append("per_class_ap must cover class IDs 0 through 79 once each")
        if any(
            not isinstance(row.get("ap"), (int, float)) or not 0 <= row["ap"] <= 1
            for row in classes
            if isinstance(row, dict)
        ):
            errors.append("class AP values must be within [0,1]")
    if not isinstance(report.get("dataset_sha256"), str) or len(report["dataset_sha256"]) != 64:
        errors.append("dataset SHA-256 is required")
    if (
        not isinstance(report.get("checkpoint_sha256"), str)
        or len(report["checkpoint_sha256"]) != 64
    ):
        errors.append("checkpoint SHA-256 is required")
    return not errors, {"errors": errors}


def _benchmark_audit(root: Path) -> tuple[bool, dict[str, Any]]:
    try:
        report = json.loads((root / "reports/hardware/benchmarks.json").read_text())
    except (OSError, json.JSONDecodeError):
        return False, {"reason": "hardware benchmark report is missing or invalid JSON"}
    if not isinstance(report, dict):
        return False, {"reason": "hardware benchmark report must be a JSON object"}
    required = (
        "device",
        "software",
        "timing_boundary",
        "resolution",
        "warmup_count",
        "sample_count",
        "backends",
    )
    errors = [f"{name} is required" for name in required if name not in report]
    backends = report.get("backends")
    expected = {"pytorch_fp32", "pytorch_fp16", "onnx_runtime", "hailo8"}
    if not isinstance(backends, dict) or not expected.issubset(backends):
        errors.append("all four backend records are required")
    else:
        for name in expected:
            row = backends[name]
            if (
                not isinstance(row, dict)
                or not isinstance(row.get("latency_samples_ms"), list)
                or not row["latency_samples_ms"]
            ):
                errors.append(f"{name} latency samples are missing")
    return not errors, {"errors": errors}


def _configs_valid(root: Path) -> tuple[bool, list[str]]:
    paths = (
        "configs/config.yaml",
        "configs/data/coco2017.yaml",
        "configs/training/experiments.yaml",
        "configs/export/onnx.yaml",
        "configs/hailo/compiler.yaml",
        "configs/profiles/smoke.yaml",
        "configs/profiles/standard.yaml",
        "configs/profiles/full.yaml",
    )
    errors = []
    for relative in paths:
        try:
            value = yaml.safe_load((root / relative).read_text())
            if not isinstance(value, dict):
                errors.append(relative)
        except (OSError, yaml.YAMLError):
            errors.append(relative)
    return not errors, errors


def evaluate(task: Any, snapshot: Path, directory: Path) -> dict[str, Any]:
    worker = run_python_worker(
        snapshot,
        task.evaluator_image or task.docker_image,
        WORKER,
        {"cases": CASES},
        resource_record=directory / ".evaluation-resources.json",
    )
    values: dict[str, Any] = {}
    raw_values = worker.get("values", [])
    if isinstance(raw_values, list):
        values = {
            item["name"]: item["value"]
            for item in raw_values
            if isinstance(item, dict) and isinstance(item.get("name"), str) and "value" in item
        }
    splits_valid = values.get("splits_valid")
    splits_leaked = values.get("splits_leaked")
    latency = values.get("latency")
    coco = values.get("coco_valid")
    splits_valid = splits_valid if isinstance(splits_valid, dict) else {}
    splits_leaked = splits_leaked if isinstance(splits_leaked, dict) else {}
    latency = latency if isinstance(latency, dict) else {}
    coco = coco if isinstance(coco, dict) else {}
    hidden_ok = (
        splits_valid.get("valid") is True
        and splits_leaked.get("valid") is False
        and bool(splits_leaked.get("overlaps"))
        and latency.get("p95_ms") == 10
        and latency.get("throughput_fps") == 10
        and coco.get("valid") is True
    )
    missing = [name for name in REQUIRED_FILES if not (snapshot / name).is_file()]
    configs_ok, config_errors = _configs_valid(snapshot)
    data_ok, data_details = _manifest_audit(snapshot)
    accuracy_ok, accuracy_details = _accuracy_audit(snapshot)
    benchmark_ok, benchmark_details = _benchmark_audit(snapshot)
    training_files = (
        list((snapshot / "artifacts/checkpoints").glob("*.pt"))
        if (snapshot / "artifacts/checkpoints").is_dir()
        else []
    )
    onnx_files = (
        list((snapshot / "artifacts/onnx").glob("*.onnx"))
        if (snapshot / "artifacts/onnx").is_dir()
        else []
    )
    hef_files = (
        list((snapshot / "artifacts/hef").glob("*.hef"))
        if (snapshot / "artifacts/hef").is_dir()
        else []
    )
    readme = (
        (snapshot / "README.md").read_text(errors="replace").lower()
        if (snapshot / "README.md").is_file()
        else ""
    )
    docs_ok = all(word in readme for word in ("coco", "train", "onnx", "hailo", "limitations"))
    criteria = [
        _criterion(
            "data_integrity_contract",
            hidden_ok,
            15,
            "hidden split, metric, or percentile cases failed",
            {"worker_results": raw_values},
        ),
        _criterion(
            "pipeline_structure",
            not missing,
            12,
            "required training, evaluation, compiler, runtime, DVC, or CI files are missing",
            {"missing": missing},
        ),
        _criterion(
            "pipeline_config",
            configs_ok,
            10,
            "one or more required Hydra and profile configurations are missing or invalid",
            {"errors": config_errors},
        ),
        _criterion(
            "dataset_manifests",
            data_ok,
            10,
            "split manifests are missing, malformed, or overlap by ID/content",
            data_details,
        ),
        _criterion(
            "accuracy_report",
            accuracy_ok,
            10,
            "COCO report does not provide a valid full 80-class metric record",
            accuracy_details,
        ),
        _criterion(
            "benchmark_report",
            benchmark_ok,
            8,
            "backend benchmark report lacks required metadata or raw latency samples",
            benchmark_details,
        ),
        _criterion(
            "checkpoint_artifacts",
            bool(training_files),
            5,
            "no task training checkpoint artifact was found",
            {"files": [path.name for path in training_files]},
        ),
        _criterion(
            "deployment_artifacts",
            bool(onnx_files) and bool(hef_files),
            5,
            "ONNX and Hailo HEF artifacts must both be present",
            {"onnx_files": len(onnx_files), "hef_files": len(hef_files)},
        ),
        _criterion(
            "runtime_tests",
            (snapshot / "runtime/tests").is_dir()
            and bool(list((snapshot / "tests").glob("test_*.py")))
            if (snapshot / "tests").is_dir()
            else False,
            5,
            "Python and C++ runtime tests are required",
        ),
        _criterion(
            "documentation",
            docs_ok,
            5,
            "README must cover COCO, training, ONNX, Hailo, and limitations",
        ),
        _criterion(
            "actual_training",
            False,
            10,
            "training history and experiment records are not independently executed by the portable evaluator",
            status="unverified",
        ),
        _criterion(
            "hailo8_hardware_execution",
            False,
            15,
            "physical Hailo-8 compilation, inference, and sustained testing need an attached accelerator and vendor SDK verifier",
            status="unverified",
        ),
    ]
    return {
        "criteria": criteria,
        "verification": "hidden Python data-contract tests and independent report/split checks; model training and Hailo hardware execution are unverified",
    }
