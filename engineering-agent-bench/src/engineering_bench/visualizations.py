"""Interactive experiment plots built only from recorded observations."""

from __future__ import annotations

import itertools
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from typing import Any

import plotly.graph_objects as go
from plotly.offline import plot

from .core import is_quality_observation
from .gpu import energy_joules
from .statistics import describe, matched_differences


def render(rows: list[dict[str, Any]], output: Path) -> str:
    valid = [r for r in rows if is_quality_observation(r)]
    models = sorted({r["model"] for r in rows})
    tasks = sorted({r["task"] for r in rows})
    figures: list[go.Figure] = []
    bar = go.Figure()
    for model in models:
        values = []
        for task in tasks:
            scores = [float(r["score"]) for r in valid if r["model"] == model and r["task"] == task]
            values.append(mean(scores) if scores else None)
        bar.add_bar(name=model, x=tasks, y=values)
    bar.update_layout(
        title="Mean independently verified score by task", barmode="group", yaxis_title="Score"
    )
    figures.append(bar)
    radar = go.Figure()
    for model in models:
        values = []
        for task in tasks:
            scores = [
                float(row["score"])
                for row in valid
                if row["model"] == model and row["task"] == task
            ]
            values.append(mean(scores) if scores else None)
        radar.add_scatterpolar(r=values, theta=tasks, fill="toself", name=model)
    radar.update_layout(title="Model scores by task", polar={"radialaxis": {"range": [0, 100]}})
    figures.append(radar)
    token = go.Figure()
    wall = go.Figure()
    vram_scatter = go.Figure()
    context = go.Figure()
    variation = go.Figure()
    criteria: dict[tuple[str, str], list[float]] = defaultdict(list)
    timeline = go.Figure()
    wall_points: list[tuple[float, float, str]] = []
    gpu_util = go.Figure()
    gpu_memory = go.Figure()
    power = go.Figure()
    energy_scatter = go.Figure()
    for row in valid:
        folder = output / row["run_id"]
        try:
            summary = json.loads((folder / "metrics/summary.json").read_text())
        except (OSError, ValueError):
            continue
        label = f"{row['model']} / {row['task']} / {row['run_id'][:8]}"
        variation.add_scatter(
            x=[f"{row['model']} / {row['task']}"], y=[row["score"]], name=label, mode="markers"
        )
        try:
            score_data = json.loads((folder / "evaluation/scores.json").read_text())
            for criterion in score_data.get("criteria", []):
                if "awarded_points" in criterion and criterion.get("max_points"):
                    value = 100 * criterion["awarded_points"] / criterion["max_points"]
                elif "passed" in criterion:
                    value = 100 if criterion["passed"] else 0
                else:
                    continue
                criteria[(row["model"], row["task"] + "/" + criterion["id"])].append(value)
        except (OSError, ValueError, KeyError, TypeError):
            pass
        try:
            inference = [
                json.loads(line)
                for line in (folder / "logs/inference.jsonl").read_text().splitlines()
            ]
            points = [
                (i, item["context_size_estimate"])
                for i, item in enumerate(inference, 1)
                if item.get("context_size_estimate") is not None
            ]
            if points:
                context.add_scatter(
                    x=[p[0] for p in points],
                    y=[p[1] for p in points],
                    name=label,
                    mode="lines+markers",
                )
        except (OSError, ValueError, KeyError):
            pass
        try:
            events = [
                json.loads(line)
                for line in (folder / "logs/lifecycle.jsonl").read_text().splitlines()
            ]
            for first_event, next_event in itertools.pairwise(events):
                duration = max(0, next_event["time"] - first_event["time"])
                timeline.add_bar(
                    y=[label],
                    x=[duration],
                    orientation="h",
                    name=first_event["state"],
                    showlegend=False,
                )
        except (OSError, ValueError, KeyError, TypeError):
            pass
        generated = summary.get("generated_tokens")
        elapsed = summary.get("agent_wall_seconds")
        if generated is not None:
            token.add_scatter(x=[generated], y=[row["score"]], name=label, mode="markers")
        if elapsed is not None:
            wall.add_scatter(x=[elapsed], y=[row["score"]], name=label, mode="markers")
            wall_points.append((elapsed, float(row["score"]), label))
        readings: dict[str, list[dict[str, Any]]] = defaultdict(list)
        try:
            for line in (folder / "metrics/gpu_resources.jsonl").read_text().splitlines():
                sample = json.loads(line)
                if sample.get("available") and sample.get("device_id"):
                    readings[sample["device_id"]].append(sample)
        except (OSError, ValueError):
            pass
        for device, samples in readings.items():
            samples.sort(key=lambda item: item["timestamp"])
            first = samples[0]["timestamp"]
            for field, figure in [
                ("gpu_percent", gpu_util),
                ("vram_used_mib", gpu_memory),
                ("power_w", power),
            ]:
                points = [
                    (s["timestamp"] - first, s[field]) for s in samples if s.get(field) is not None
                ]
                if points:
                    figure.add_scatter(
                        x=[p[0] for p in points],
                        y=[p[1] for p in points],
                        name=f"{label} / {device}",
                        mode="lines+markers",
                    )
            memory_values = [
                s["vram_used_mib"] for s in samples if s.get("vram_used_mib") is not None
            ]
            if memory_values:
                vram_scatter.add_scatter(
                    x=[max(memory_values)],
                    y=[row["score"]],
                    name=f"{label} / {device}",
                    mode="markers",
                )
            energy = energy_joules(
                [(s["timestamp"], s["power_w"]) for s in samples if s.get("power_w") is not None]
            )
            if energy is not None:
                energy_scatter.add_scatter(
                    x=[energy], y=[row["score"]], name=f"{label} / {device}", mode="markers"
                )
    criterion_names = sorted({key[1] for key in criteria})
    heatmap = go.Figure(
        go.Heatmap(
            x=models,
            y=criterion_names,
            z=[
                [
                    mean(criteria[(model, criterion)]) if criteria.get((model, criterion)) else None
                    for model in models
                ]
                for criterion in criterion_names
            ],
            zmin=0,
            zmax=100,
        )
    )
    heatmap.update_layout(title="Per-criterion score (%)")
    figures.append(heatmap)
    frontier = go.Figure()
    ordered = sorted(wall_points)
    best = float("-inf")
    frontier_points = []
    for elapsed, quality, label in ordered:
        if quality > best:
            frontier_points.append((elapsed, quality, label))
            best = quality
    if frontier_points:
        frontier.add_scatter(
            x=[p[0] for p in frontier_points],
            y=[p[1] for p in frontier_points],
            text=[p[2] for p in frontier_points],
            mode="lines+markers",
        )
    figures.append(
        frontier.update_layout(
            title="Quality versus wall time Pareto frontier",
            xaxis_title="Seconds",
            yaxis_title="Score",
        )
    )
    timeline.update_layout(
        title="Lifecycle timeline (durations in event order)",
        barmode="stack",
        xaxis_title="Seconds",
    )
    figures.append(timeline)
    variation.update_layout(title="Run-to-run score variation", yaxis_title="Score")
    figures.append(variation)
    for figure, title, xaxis in [
        (token, "Quality versus generated tokens", "Generated tokens (may be estimates)"),
        (wall, "Quality versus agent wall time", "Seconds"),
        (vram_scatter, "Quality versus peak device VRAM", "MiB (device-wide)"),
        (context, "Estimated context size (UTF-8 bytes)", "Inference request"),
        (energy_scatter, "Quality versus device-wide energy", "Joules (not model attributed)"),
        (gpu_util, "GPU utilization over time", "Seconds"),
        (gpu_memory, "VRAM use over time", "Seconds"),
        (power, "GPU power over time", "Seconds"),
    ]:
        figure.update_layout(title=title, xaxis_title=xaxis)
        figures.append(figure)
    failures = Counter(row["state"] for row in rows)
    failures_fig = go.Figure(go.Bar(x=list(failures), y=list(failures.values())))
    failures_fig.update_layout(title="Run terminal states", yaxis_title="Runs")
    figures.append(failures_fig)
    stats = {
        model: describe([float(r["score"]) for r in valid if r["model"] == model])
        for model in models
    }
    pairs = [
        matched_differences(rows, models[i], models[j])
        for i in range(len(models))
        for j in range(i + 1, len(models))
    ]
    import html

    content = (
        "<h2>Statistics</h2><pre>"
        + html.escape(json.dumps({"models": stats, "matched_pairs": pairs}, indent=2))
        + "</pre>"
    )
    content += "<p>Confidence intervals are omitted for fewer than 30 observations; no significance is inferred. Device energy is not attributable to the model. Empty charts indicate unavailable measurements. Ratios of quality to resources can be unstable near zero and do not imply causation.</p>"
    for index, figure in enumerate(figures):
        content += plot(figure, include_plotlyjs=index == 0, output_type="div")
    return content
