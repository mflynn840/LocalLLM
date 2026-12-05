"""Framework-independent dataset and measurement contracts."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

ROLES = ("train", "model_selection", "calibration", "final_validation")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def validate_split_manifests(splits: Mapping[str, Sequence[Mapping[str, Any]]]) -> dict[str, Any]:
    """Check unique IDs and content-disjoint role manifests without reading images."""
    errors: list[str] = []
    overlaps: dict[str, list[str]] = {}
    duplicate_hashes: dict[str, list[str]] = {}
    if any(role not in splits for role in ROLES):
        errors.append("missing required split role")
    role_ids: dict[str, set[str]] = {}
    role_hashes: dict[str, set[str]] = {}
    id_owners: dict[str, set[str]] = defaultdict(set)
    hash_owners: dict[str, set[str]] = defaultdict(set)
    for role in ROLES:
        records = splits.get(role, ())
        if not isinstance(records, Sequence) or isinstance(records, (str, bytes)):
            errors.append(f"{role} manifest must be a list")
            continue
        ids: list[str] = []
        hashes: list[str] = []
        for index, row in enumerate(records):
            if not isinstance(row, Mapping):
                errors.append(f"{role}[{index}] must be an object")
                continue
            image_id = row.get("image_id")
            digest = row.get("sha256")
            if not isinstance(image_id, (str, int)) or not str(image_id):
                errors.append(f"{role}[{index}] has invalid image_id")
                continue
            if not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
                errors.append(f"{role}[{index}] has invalid sha256")
                continue
            stable_id = str(image_id)
            ids.append(stable_id)
            hashes.append(digest)
            id_owners[stable_id].add(role)
            hash_owners[digest].add(role)
        role_ids[role] = set(ids)
        role_hashes[role] = set(hashes)
        if len(ids) != len(set(ids)):
            errors.append(f"{role} contains duplicate image IDs")
        if len(hashes) != len(set(hashes)):
            errors.append(f"{role} contains duplicate content hashes")
    for image_id, owners in id_owners.items():
        if len(owners) > 1:
            overlaps[image_id] = sorted(owners)
    for digest, owners in hash_owners.items():
        if len(owners) > 1:
            duplicate_hashes[digest] = sorted(owners)
    return {
        "valid": not errors and not overlaps and not duplicate_hashes,
        "errors": errors,
        "overlaps": overlaps,
        "duplicate_hashes": duplicate_hashes,
    }


def summarize_latency(
    samples_ms: Sequence[float], duration_seconds: float, completed_frames: int
) -> dict[str, float | int]:
    """Summarize latency samples using nearest-rank p95 and p99."""
    samples = [float(value) for value in samples_ms]
    duration = float(duration_seconds)
    if not samples or any(not math.isfinite(value) or value <= 0 for value in samples):
        raise ValueError("latency samples must be non-empty, finite, and positive")
    if not math.isfinite(duration) or duration <= 0 or completed_frames <= 0:
        raise ValueError("duration and completed frame count must be positive")
    ordered = sorted(samples)

    def percentile(fraction: float) -> float:
        index = max(0, math.ceil(fraction * len(ordered)) - 1)
        return ordered[index]

    return {
        "sample_count": len(ordered),
        "mean_ms": sum(ordered) / len(ordered),
        "median_ms": (ordered[(len(ordered) - 1) // 2] + ordered[len(ordered) // 2]) / 2,
        "p95_ms": percentile(0.95),
        "p99_ms": percentile(0.99),
        "max_ms": ordered[-1],
        "throughput_fps": int(completed_frames) / duration,
    }


def validate_coco_summary(metrics: Mapping[str, Any]) -> dict[str, Any]:
    """Validate metric fields and a complete 80-class AP table, not accuracy claims."""
    errors: list[str] = []
    scalar_fields = (
        "map50",
        "map75",
        "map50_95",
        "ap_small",
        "ap_medium",
        "ap_large",
        "precision",
        "recall",
    )
    for field in scalar_fields:
        value = metrics.get(field)
        if not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
            errors.append(f"{field} must be finite and within [0, 1]")
    classes = metrics.get("per_class_ap")
    if not isinstance(classes, list) or len(classes) != 80:
        errors.append("per_class_ap must contain 80 records")
    else:
        seen: set[int] = set()
        for row in classes:
            if not isinstance(row, Mapping):
                errors.append("per_class_ap records must be objects")
                continue
            class_id, ap = row.get("class_id"), row.get("ap")
            if not isinstance(class_id, int) or not 0 <= class_id < 80 or class_id in seen:
                errors.append("per_class_ap class IDs must be unique values from 0 to 79")
                continue
            seen.add(class_id)
            if not isinstance(ap, (int, float)) or not math.isfinite(ap) or not 0 <= ap <= 1:
                errors.append(f"class {class_id} AP must be finite and within [0, 1]")
        if seen != set(range(80)):
            errors.append("per_class_ap must cover class IDs 0 through 79")
    return {"valid": not errors, "errors": errors}
