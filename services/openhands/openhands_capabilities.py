#!/usr/bin/env python3
"""Deterministic, opt-in inspection helpers for OpenHands engineering workflows.

Only the Python standard library is required. Optional operations report the
missing package and installation hint instead of importing it at startup.
"""
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import importlib.util
import json
import math
import os
import platform
import re
import statistics
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any


def emit(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2, default=str))


def repo_tree(root: Path, limit: int) -> dict[str, Any]:
    root = root.resolve(strict=True)
    files: list[dict[str, Any]] = []
    extensions: Counter[str] = Counter()
    skipped = 0
    for current, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in {".git", ".venv", "node_modules", "__pycache__", ".mypy_cache", ".pytest_cache"})
        for name in sorted(names):
            path = Path(current) / name
            if name == ".env" or name.endswith((".pem", ".key")) or name in {"id_rsa", "id_ed25519"}:
                skipped += 1
                continue
            if path.is_symlink():
                skipped += 1
                continue
            try:
                size = path.stat().st_size
            except OSError:
                skipped += 1
                continue
            ext = path.suffix.lower() or "[no extension]"
            extensions[ext] += 1
            if len(files) < limit:
                files.append({"path": path.relative_to(root).as_posix(), "bytes": size})
            else:
                skipped += 1
    return {"root": str(root), "files_shown": len(files), "truncated": skipped > 0,
            "skipped_or_unshown": skipped, "extensions": extensions.most_common(40), "files": files}


def python_sources(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*.py") if not any(
        part in {".git", ".venv", "venv", "node_modules", "__pycache__", ".tox"} for part in p.parts
    ) and not p.is_symlink())


def dependency_graph(root: Path) -> dict[str, Any]:
    root = root.resolve(strict=True)
    sources = python_sources(root)
    modules: dict[str, Path] = {}
    for file in sources:
        rel = file.relative_to(root).with_suffix("")
        name = ".".join(rel.parts)
        if name.endswith(".__init__"):
            name = name[:-9]
        modules[name] = file
    graph: dict[str, set[str]] = {name: set() for name in modules}
    parse_errors: list[dict[str, Any]] = []
    for name, file in modules.items():
        try:
            tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        except (OSError, UnicodeError, SyntaxError) as exc:
            parse_errors.append({"path": file.relative_to(root).as_posix(), "error": str(exc)})
            continue
        for node in ast.walk(tree):
            imported: list[str] = []
            if isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    package = name.split(".")[:-1]
                    base = ".".join(package[:max(0, len(package) - node.level + 1)] + ([base] if base else []))
                imported.append(base)
                imported.extend(f"{base}.{alias.name}" for alias in node.names if alias.name != "*")
            for target in imported:
                matches = [candidate for candidate in modules if target == candidate or target.startswith(candidate + ".")]
                if matches:
                    graph[name].add(max(matches, key=len))
    cycles: list[list[str]] = []
    state: dict[str, int] = {}
    stack: list[str] = []
    seen_cycles: set[tuple[str, ...]] = set()

    def visit(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for child in sorted(graph[node]):
            if state.get(child, 0) == 0:
                visit(child)
            elif state.get(child) == 1:
                cycle = stack[stack.index(child):] + [child]
                rotations = [tuple(cycle[i:-1] + cycle[:i] + [cycle[i]]) for i in range(len(cycle) - 1)]
                canonical = min(rotations)
                if canonical not in seen_cycles:  # pragma: no branch - each DFS back edge yields one simple cycle.
                    seen_cycles.add(canonical)
                    cycles.append(cycle)
        stack.pop()
        state[node] = 2

    for node in graph:
        if state.get(node, 0) == 0:
            visit(node)
    return {"root": str(root), "source_count": len(sources),
            "edges": sum(map(len, graph.values())),
            "graph": {k: sorted(v) for k, v in graph.items() if v},
            "cycles": cycles, "parse_errors": parse_errors,
            "note": "Static Python import approximation; dynamic imports and namespace packages may be missed."}


def complexity(root: Path, limit: int) -> dict[str, Any]:
    root = root.resolve(strict=True)
    rows: list[dict[str, Any]] = []
    for file in python_sources(root.resolve(strict=True)):
        try:
            tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        except (OSError, UnicodeError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            decisions = sum(isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While,
                                                 ast.ExceptHandler, ast.IfExp, ast.Assert,
                                                 ast.comprehension)) for child in ast.walk(node))
            decisions += sum(isinstance(child, ast.BoolOp) and len(child.values) > 1 for child in ast.walk(node))
            rows.append({"path": file.relative_to(root).as_posix(), "name": node.name,
                         "line": node.lineno, "end_line": getattr(node, "end_lineno", node.lineno),
                         "cyclomatic_estimate": 1 + decisions})
    rows.sort(key=lambda r: (-r["cyclomatic_estimate"], r["path"], r["line"]))
    return {"function_count": len(rows), "shown": rows[:limit], "truncated": len(rows) > limit,
            "note": "AST-based estimate; not a replacement for a language-aware analyzer such as Ruff, Radon, or Lizard."}


def duplicates(root: Path, minimum_lines: int) -> dict[str, Any]:
    root = root.resolve(strict=True)
    blocks: dict[str, list[dict[str, Any]]] = {}
    for file in python_sources(root):
        try:
            tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        except (OSError, UnicodeError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                text = ast.dump(node, annotate_fields=True, include_attributes=False)
                digest = hashlib.sha256(text.encode()).hexdigest()
                line_count = getattr(node, "end_lineno", node.lineno) - node.lineno + 1
                if line_count >= minimum_lines:
                    blocks.setdefault(digest, []).append({"path": file.relative_to(root).as_posix(),
                        "name": node.name, "line": node.lineno, "lines": line_count})
    groups = [items for items in blocks.values() if len(items) > 1]
    groups.sort(key=lambda items: (-max(x["lines"] for x in items), items[0]["path"]))
    return {"duplicate_groups": groups, "count": len(groups),
            "note": "Exact AST duplicates only; renamed variables, generated code, and cross-language clones are not detected."}


def environment(packages: list[str]) -> dict[str, Any]:
    return {"python": sys.version.split()[0], "implementation": platform.python_implementation(),
            "platform": platform.platform(), "cwd": str(Path.cwd()),
            "packages": {name: importlib.util.find_spec(name) is not None for name in packages}}


def logs(path: Path, limit: int) -> dict[str, Any]:
    patterns = {"error": re.compile(r"\b(error|exception|fatal|traceback)\b", re.I),
                "warning": re.compile(r"\b(warn(?:ing)?)\b", re.I)}
    counts: Counter[str] = Counter()
    matches: list[dict[str, Any]] = []
    with path.open(encoding="utf-8", errors="replace") as stream:
        for line_no, line in enumerate(stream, 1):
            labels = [name for name, pattern in patterns.items() if pattern.search(line)]
            counts.update(labels)
            if labels and len(matches) < limit:
                matches.append({"line": line_no, "labels": labels, "text": line.rstrip()[:1000]})
    return {"path": str(path.resolve()), "counts": dict(counts), "matches": matches, "truncated": sum(counts.values()) > len(matches)}


def git_diff(root: Path) -> dict[str, Any]:
    result = subprocess.run(["git", "diff", "--no-ext-diff", "--no-textconv", "--stat", "HEAD", "--"],
                            cwd=root, text=True, capture_output=True, check=False, timeout=30)
    check = subprocess.run(["git", "diff", "--no-ext-diff", "--no-textconv", "--check", "HEAD", "--"],
                           cwd=root, text=True, capture_output=True, check=False, timeout=30)
    return {"root": str(root.resolve()), "stat": result.stdout[-12000:], "stat_exit_code": result.returncode,
            "whitespace_exit_code": check.returncode, "whitespace_output": check.stdout[-12000:],
            "errors": result.stderr[-3000:] or check.stderr[-3000:]}


def csv_inspect(path: Path, limit: int, class_column: str | None) -> dict[str, Any]:
    counts: Counter[str] = Counter()
    missing: Counter[str] = Counter()
    rows: list[dict[str, str]] = []
    total = 0
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames:
            raise ValueError("CSV needs a header row.")
        if class_column and class_column not in reader.fieldnames:
            raise ValueError(f"Class column {class_column!r} is not present; columns: {reader.fieldnames}")
        for row in reader:
            total += 1
            for key, value in row.items():
                if value is None or not value.strip():
                    missing[key] += 1
            if class_column:
                counts[row.get(class_column, "<missing>")] += 1
            if len(rows) < limit:
                rows.append(row)
    return {"path": str(path.resolve()), "rows": total, "columns": reader.fieldnames,
            "missing_values": dict(missing), "class_distribution": dict(counts) if class_column else None,
            "sample": rows, "sample_truncated": total > len(rows)}


def notebook_inspect(path: Path, limit: int) -> dict[str, Any]:
    """Inspect notebook structure and outputs without executing notebook code."""
    try:
        notebook = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid notebook JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    if not isinstance(notebook, dict) or not isinstance(notebook.get("cells"), list):
        raise ValueError("Notebook must be a JSON object with a cells array.")
    cells = []
    counts: Counter[str] = Counter()
    code_lines = 0
    output_cells = 0
    for index, cell in enumerate(notebook["cells"]):
        if not isinstance(cell, dict):
            raise ValueError(f"Notebook cell {index} must be an object.")
        kind = cell.get("cell_type")
        if kind not in {"code", "markdown", "raw"}:
            raise ValueError(f"Notebook cell {index} has unsupported cell_type {kind!r}.")
        source = cell.get("source", "")
        source_text = "".join(source) if isinstance(source, list) else source
        if not isinstance(source_text, str):
            raise ValueError(f"Notebook cell {index} source must be a string or string array.")
        outputs = cell.get("outputs", []) if kind == "code" else []
        if not isinstance(outputs, list):
            raise ValueError(f"Notebook cell {index} outputs must be an array.")
        counts[kind] += 1
        code_lines += source_text.count("\n") + bool(source_text)
        output_cells += bool(outputs)
        if len(cells) < limit:
            cells.append({"index": index, "type": kind, "source_lines": len(source_text.splitlines()),
                          "execution_count": cell.get("execution_count") if kind == "code" else None,
                          "output_count": len(outputs), "source_preview": source_text[:320]})
    return {"path": str(path.resolve()), "format": "ipynb", "nbformat": notebook.get("nbformat"),
            "nbformat_minor": notebook.get("nbformat_minor"), "cell_count": len(notebook["cells"]),
            "cell_types": dict(counts), "code_source_lines": code_lines, "code_cells_with_outputs": output_cells,
            "shown_cells": cells, "truncated": len(notebook["cells"]) > len(cells),
            "executed": False, "note": "Inspection is read-only; code cells were not executed."}


def image_info(path: Path) -> dict[str, Any]:
    if importlib.util.find_spec("PIL") is None:
        raise RuntimeError("Image inspection requires Pillow. Install it in the active environment: python -m pip install Pillow")
    from PIL import Image
    with Image.open(path) as image:
        result = {"path": str(path.resolve()), "format": image.format, "mode": image.mode,
                  "size": list(image.size), "bands": list(image.getbands()), "frames": getattr(image, "n_frames", 1)}
        image.verify()
        return result


def compare_images(left: Path, right: Path) -> dict[str, Any]:
    if importlib.util.find_spec("PIL") is None:
        raise RuntimeError("Image comparison requires Pillow. Install it in the active environment: python -m pip install Pillow")
    from PIL import Image, ImageChops, ImageStat
    with Image.open(left) as a, Image.open(right) as b:
        if a.size != b.size:
            raise ValueError(f"Image dimensions differ: {a.size} versus {b.size}")
        a = a.convert("RGB")
        b = b.convert("RGB")
        diff = ImageChops.difference(a, b)
        means = ImageStat.Stat(diff).mean
        extrema = diff.getextrema()
        return {"left": str(left.resolve()), "right": str(right.resolve()), "size": list(a.size),
                "mean_absolute_error_rgb": means, "max_absolute_error_rgb": [v[1] for v in extrema],
                "identical": all(v == 0 for v in means)}


def classification_metrics(path: Path, truth: str, prediction: str) -> dict[str, Any]:
    matrix: Counter[tuple[str, str]] = Counter()
    labels: set[str] = set()
    total = 0
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or truth not in reader.fieldnames or prediction not in reader.fieldnames:
            raise ValueError(f"CSV must contain columns {truth!r} and {prediction!r}; found {reader.fieldnames}")
        for row in reader:
            actual, predicted = (row.get(truth) or "").strip(), (row.get(prediction) or "").strip()
            if not actual or not predicted:
                raise ValueError(f"Empty truth or prediction at CSV data row {total + 2}")
            labels.update((actual, predicted))
            matrix[(actual, predicted)] += 1
            total += 1
    if total == 0:
        raise ValueError("No labeled rows found.")
    per_class = {}
    for label in sorted(labels):
        tp = matrix[(label, label)]
        fp = sum(count for (actual, predicted), count in matrix.items() if actual != label and predicted == label)
        fn = sum(count for (actual, predicted), count in matrix.items() if actual == label and predicted != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {"precision": precision, "recall": recall, "f1": f1, "support": tp + fn}
    accuracy = sum(matrix[(label, label)] for label in labels) / total
    return {"rows": total, "labels": sorted(labels), "confusion_matrix": {
        "rows_actual_columns_predicted": {actual: {pred: matrix[(actual, pred)] for pred in sorted(labels)} for actual in sorted(labels)}},
        "accuracy": accuracy, "per_class": per_class,
        "macro_f1": statistics.mean(v["f1"] for v in per_class.values())}


def split_check(path: Path, sample_id: str, split: str) -> dict[str, Any]:
    occurrences: dict[str, set[str]] = {}
    rows = 0
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or sample_id not in reader.fieldnames or split not in reader.fieldnames:
            raise ValueError(f"CSV must contain columns {sample_id!r} and {split!r}; found {reader.fieldnames}")
        for row in reader:
            key, group = (row.get(sample_id) or "").strip(), (row.get(split) or "").strip()
            if not key or not group:
                raise ValueError(f"Missing ID or split at CSV data row {rows + 2}")
            occurrences.setdefault(key, set()).add(group)
            rows += 1
    leaks = [{"id": key, "splits": sorted(groups)} for key, groups in sorted(occurrences.items()) if len(groups) > 1]
    return {"rows": rows, "unique_ids": len(occurrences), "leakage_count": len(leaks), "leaks": leaks[:200],
            "passed": not leaks, "note": "Repeated IDs are treated as leakage across split labels; validate grouping semantics for the dataset."}


def iq_inspect(path: Path, i_column: str, q_column: str, sample_rate: float | None) -> dict[str, Any]:
    samples: list[complex] = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or i_column not in reader.fieldnames or q_column not in reader.fieldnames:
            raise ValueError(f"CSV must contain I/Q columns {i_column!r}/{q_column!r}; found {reader.fieldnames}")
        for index, row in enumerate(reader, 2):
            try:
                samples.append(complex(float(row[i_column]), float(row[q_column])))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid I/Q sample at CSV row {index}") from exc
    if not samples:
        raise ValueError("No I/Q samples found.")
    mean_i = statistics.mean(x.real for x in samples)
    mean_q = statistics.mean(x.imag for x in samples)
    centered_power = statistics.mean(abs(x - complex(mean_i, mean_q)) ** 2 for x in samples)
    return {"samples": len(samples), "sample_rate_hz": sample_rate,
            "mean_i": mean_i, "mean_q": mean_q,
            "mean_power": statistics.mean(abs(x) ** 2 for x in samples),
            "centered_rms": math.sqrt(centered_power),
            "peak_magnitude": max(map(abs, samples)),
            "warning": "Power is in input units squared; SNR requires a signal/noise model and is not inferred from samples alone."}


def benchmark(command: list[str], repeats: int, timeout: int) -> dict[str, Any]:
    if not command:
        raise ValueError("Provide a command after --, for example: benchmark -- python -m pytest")
    runs = []
    for index in range(repeats):
        start = time.perf_counter()
        proc = subprocess.run(command, text=True, capture_output=True, check=False, timeout=timeout)
        elapsed = time.perf_counter() - start
        runs.append({"run": index + 1, "seconds": round(elapsed, 6), "exit_code": proc.returncode,
                     "stdout_tail": proc.stdout[-2000:], "stderr_tail": proc.stderr[-2000:]})
    times = [r["seconds"] for r in runs]
    ordered = sorted(times)
    p95 = ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]
    return {"command": command, "runs": runs, "median_seconds": statistics.median(times),
            "mean_seconds": statistics.mean(times), "p95_seconds": p95,
            "all_passed": all(r["exit_code"] == 0 for r in runs)}


def quaternion(x: float, y: float, z: float, w: float) -> dict[str, Any]:
    norm = math.sqrt(x*x + y*y + z*z + w*w)
    if norm <= 1e-12:
        raise ValueError("Quaternion norm is zero; a rotation cannot be recovered.")
    qx, qy, qz, qw = (v / norm for v in (x, y, z, w))
    roll = math.atan2(2*(qw*qx + qy*qz), 1-2*(qx*qx+qy*qy))
    sinp = max(-1.0, min(1.0, 2*(qw*qy-qz*qx)))
    pitch = math.asin(sinp)
    yaw = math.atan2(2*(qw*qz+qx*qy), 1-2*(qy*qy+qz*qz))
    return {"input_xyzw": [x, y, z, w], "norm": norm, "normalized_xyzw": [qx, qy, qz, qw],
            "euler_rpy_radians": [roll, pitch, yaw], "euler_rpy_degrees": [math.degrees(v) for v in (roll, pitch, yaw)],
            "warning": "Verify coordinate handedness, frame direction, and quaternion ordering against the message definition."}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    tree = sub.add_parser("tree", help="Summarize repository files and extensions")
    tree.add_argument("root", type=Path, nargs="?", default=Path.cwd())
    tree.add_argument("--limit", type=int, default=500)
    deps = sub.add_parser("deps", help="Build an approximate local Python import graph and find cycles")
    deps.add_argument("root", type=Path, nargs="?", default=Path.cwd())
    for name, help_text in (("complexity", "Rank Python functions by AST decision count"),
                            ("duplicates", "Find exact duplicate Python functions/classes")):
        item = sub.add_parser(name, help=help_text)
        item.add_argument("root", type=Path, nargs="?", default=Path.cwd())
        if name == "complexity":
            item.add_argument("--limit", type=int, default=100)
        else:
            item.add_argument("--minimum-lines", type=int, default=8)
    env = sub.add_parser("environment", help="Report runtime versions and package availability, without values/secrets")
    env.add_argument("packages", nargs="*", default=["pytest", "numpy", "PIL", "torch", "onnx", "coverage", "ruff"])
    log = sub.add_parser("logs", help="Count warning/error patterns and show bounded matching lines")
    log.add_argument("path", type=Path)
    log.add_argument("--limit", type=int, default=100)
    diff = sub.add_parser("diff", help="Summarize tracked Git diff and run diff --check")
    diff.add_argument("root", type=Path, nargs="?", default=Path.cwd())
    data = sub.add_parser("csv", help="Inspect a CSV dataset and optionally count class distribution")
    data.add_argument("path", type=Path)
    data.add_argument("--limit", type=int, default=20)
    data.add_argument("--class-column")
    notebook = sub.add_parser("notebook", help="Inspect Jupyter notebook structure without executing code")
    notebook.add_argument("path", type=Path)
    notebook.add_argument("--limit", type=int, default=30)
    image = sub.add_parser("image", help="Validate an image and report its format, dimensions, and color mode")
    image.add_argument("path", type=Path)
    image_diff = sub.add_parser("image-compare", help="Compare equal-sized images with mean and maximum RGB error")
    image_diff.add_argument("left", type=Path)
    image_diff.add_argument("right", type=Path)
    metric = sub.add_parser("metrics", help="Compute multiclass classification metrics from truth/prediction CSV columns")
    metric.add_argument("path", type=Path)
    metric.add_argument("--truth", default="truth")
    metric.add_argument("--prediction", default="prediction")
    split = sub.add_parser("split-check", help="Detect IDs that occur in more than one dataset split")
    split.add_argument("path", type=Path)
    split.add_argument("--id-column", default="id")
    split.add_argument("--split-column", default="split")
    iq = sub.add_parser("iq", help="Inspect IQ CSV sample power and RMS; does not guess SNR")
    iq.add_argument("path", type=Path)
    iq.add_argument("--i-column", default="I")
    iq.add_argument("--q-column", default="Q")
    iq.add_argument("--sample-rate", type=float)
    bench = sub.add_parser("benchmark", help="Run a command repeatedly and summarize wall-clock latency")
    bench.add_argument("--repeats", type=int, default=5)
    bench.add_argument("--timeout", type=int, default=300)
    bench.add_argument("cmd", nargs=argparse.REMAINDER, help="Command after --")
    pose = sub.add_parser("quaternion", help="Normalize an xyzw quaternion and convert it to roll-pitch-yaw")
    pose.add_argument("xyzw", nargs=4, type=float, metavar=("X", "Y", "Z", "W"))
    args = parser.parse_args()
    try:
        if args.command == "tree":
            if not 1 <= args.limit <= 10000: raise ValueError("--limit must be between 1 and 10000")
            result = repo_tree(args.root, args.limit)
        elif args.command == "deps": result = dependency_graph(args.root)
        elif args.command == "complexity":
            if not 1 <= args.limit <= 10000: raise ValueError("--limit must be between 1 and 10000")
            result = complexity(args.root, args.limit)
        elif args.command == "duplicates":
            if not 2 <= args.minimum_lines <= 100000: raise ValueError("--minimum-lines must be at least 2")
            result = duplicates(args.root, args.minimum_lines)
        elif args.command == "environment": result = environment(args.packages)
        elif args.command == "logs": result = logs(args.path.resolve(strict=True), args.limit)
        elif args.command == "diff": result = git_diff(args.root.resolve(strict=True))
        elif args.command == "csv": result = csv_inspect(args.path.resolve(strict=True), args.limit, args.class_column)
        elif args.command == "notebook":
            if not 1 <= args.limit <= 1000: raise ValueError("--limit must be between 1 and 1000")
            result = notebook_inspect(args.path.resolve(strict=True), args.limit)
        elif args.command == "image": result = image_info(args.path.resolve(strict=True))
        elif args.command == "image-compare": result = compare_images(args.left.resolve(strict=True), args.right.resolve(strict=True))
        elif args.command == "metrics": result = classification_metrics(args.path.resolve(strict=True), args.truth, args.prediction)
        elif args.command == "split-check": result = split_check(args.path.resolve(strict=True), args.id_column, args.split_column)
        elif args.command == "iq": result = iq_inspect(args.path.resolve(strict=True), args.i_column, args.q_column, args.sample_rate)
        elif args.command == "benchmark":
            if not 1 <= args.repeats <= 100: raise ValueError("--repeats must be between 1 and 100")
            if not 1 <= args.timeout <= 86400: raise ValueError("--timeout must be between 1 and 86400 seconds")
            cmd = args.cmd[1:] if args.cmd[:1] == ["--"] else args.cmd
            result = benchmark(cmd, args.repeats, args.timeout)
        elif args.command == "quaternion": result = quaternion(*args.xyzw)
        else: raise AssertionError(args.command)  # pragma: no cover - argparse restricts command choices.
        emit(result)
        return int(args.command == "benchmark" and not result["all_passed"])
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, csv.Error) as exc:
        parser.exit(2, f"openhands-cap: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
