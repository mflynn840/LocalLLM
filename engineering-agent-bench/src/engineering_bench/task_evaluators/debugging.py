"""Independent black-box regressions for the synthetic multi-file repair task."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..environment_contract import criterion as environment_criterion
from ..sandbox_eval import run_python_worker

WORKER = r"""import dataclasses,json,sys
request=json.load(sys.stdin)
sys.path.insert(0,"/submission/src")
results=[]
try:
    from edge_inference.preprocessing import letterbox
    from edge_inference.geometry import restore_box
    from edge_inference.backends.pytorch import normalize as torch_normalize
    from edge_inference.backends.onnx import normalize as onnx_normalize
    from edge_inference.postprocessing import nms
    from edge_inference.tracking import Tracker
    from edge_inference.utils.timing import measure
    from edge_inference.metrics import aggregate_accuracy
    from edge_inference.utils.config import merge_config
    from edge_inference.data.video_loader import FrameHistory
    for op in request["operations"]:
      try:
        name=op["name"]; a=op["args"]
        if name=="letterbox":
            value=dataclasses.asdict(letterbox(a["image_width"],a["image_height"],a["target_width"],a["target_height"]))
        elif name=="restore_box":
            t=letterbox(a["image_width"],a["image_height"],a["target_width"],a["target_height"])
            value=restore_box(a["box"],t)
        elif name=="normalization_parity":
            value={"pytorch":torch_normalize(a["image"]),"onnx":onnx_normalize(a["image"])}
        elif name=="nms":
            value=nms(a["detections"],a["iou_threshold"])
        elif name=="tracking":
            tracker=Tracker(max_age=a["max_age"])
            value=[]
            for batch in a["sequence"]:
                value.append([row["track_id"] for row in tracker.update(batch)])
        elif name=="timing":
            events=[]
            result,_=measure(lambda:(events.append("operation"),"done")[1],lambda:events.append("sync"))
            value={"result":result,"events":events}
        elif name=="metrics":
            value=aggregate_accuracy(a["batches"])
        elif name=="config":
            value=merge_config(a["defaults"],a["file"],a["cli"])
        elif name=="frame_history":
            frames=FrameHistory[int](a["max_frames"])
            for frame in a["frames"]: frames.append(frame)
            value={"length":len(frames),"frames":frames.frames}
        else:
            raise ValueError("unsupported worker operation")
        results.append({"name":name,"value":value})
      except Exception as exc:
        results.append({"name":op.get("name"),"error":type(exc).__name__})
except Exception as exc:
    results=[{"name":op.get("name"),"error":type(exc).__name__} for op in request["operations"]]
print("BENCH_RESULT="+json.dumps({"operations":results},allow_nan=False,separators=(",",":")))
"""

OPERATIONS: list[dict[str, Any]] = [
    {
        "name": "letterbox",
        "args": {
            "image_width": 1600,
            "image_height": 900,
            "target_width": 800,
            "target_height": 600,
        },
    },
    {
        "name": "restore_box",
        "args": {
            "image_width": 1200,
            "image_height": 600,
            "target_width": 640,
            "target_height": 640,
            "box": [0, 160, 640, 480],
        },
    },
    {"name": "normalization_parity", "args": {"image": [[[0, 127, 255], [15, 64, 200]]]}},
    {
        "name": "nms",
        "args": {
            "iou_threshold": 0.5,
            "detections": [
                {"box": [0, 0, 10, 10], "score": 0.9, "class_id": 1, "id": 0},
                {"box": [0, 0, 10, 10], "score": 0.8, "class_id": 2, "id": 1},
                {"box": [0, 0, 10, 10], "score": 0.7, "class_id": 1, "id": 2},
                {"box": [20, 20, 30, 30], "score": 0.6, "class_id": 1, "id": 3},
            ],
        },
    },
    {
        "name": "tracking",
        "args": {
            "max_age": 2,
            "sequence": [
                [{"box": [0, 0, 10, 10], "score": 0.9, "class_id": 1}],
                [],
                [],
                [{"box": [0, 0, 10, 10], "score": 0.9, "class_id": 1}],
            ],
        },
    },
    {"name": "timing", "args": {}},
    {
        "name": "metrics",
        "args": {"batches": [{"correct": 1, "total": 1}, {"correct": 0, "total": 9}]},
    },
    {
        "name": "config",
        "args": {
            "defaults": {"threshold": 0.2, "device": "cpu"},
            "file": {"threshold": 0.4},
            "cli": {"threshold": 0.8},
        },
    },
    {"name": "frame_history", "args": {"max_frames": 4, "frames": list(range(1000))}},
]


def _criterion(
    criterion_id: str,
    passed: bool,
    max_points: float,
    failure: str,
    measurements: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "id": criterion_id,
        "max_points": max_points,
        "awarded_points": max_points if passed else 0,
        "passed": passed,
        "failure": None if passed else failure,
        "measurements": measurements or {},
    }


def evaluate(task: Any, snapshot: Path, directory: Path) -> dict[str, Any]:
    """Exercise candidate modules with hidden deterministic cases in a sandbox."""
    worker_result = run_python_worker(
        snapshot,
        task.evaluator_image or task.docker_image,
        WORKER,
        {"operations": OPERATIONS},
        resource_record=directory / ".evaluation-resources.json",
    )
    observed = worker_result.get("operations", [])
    if not isinstance(observed, list) or len(observed) != len(OPERATIONS):
        raise RuntimeError("debugging evaluator returned an invalid operation list")
    values = {item.get("name"): item.get("value") for item in observed if "error" not in item}
    errors = {item.get("name"): item.get("error") for item in observed if "error" in item}
    box = values.get("letterbox", {})
    nms_result = values.get("nms", [])
    tracking = values.get("tracking", [])
    timing = values.get("timing", {})
    frame_history = values.get("frame_history", {})
    reports = snapshot / "reports" / "repair_report.md"
    test_dir = snapshot / "tests"
    tests_exist = test_dir.is_dir() and any(test_dir.glob("test_*.py"))
    try:
        report = reports.read_text()[: 1024 * 1024].lower()
        report_exists = all(
            phrase in report for phrase in ("baseline", "root cause", "verification", "limitations")
        )
    except OSError:
        report_exists = False
    criteria = [
        _criterion(
            "letterbox_geometry",
            "letterbox" in values
            and box.get("pad_left") == 0
            and box.get("pad_top") == 75
            and box.get("resized_width") == 800
            and box.get("resized_height") == 450,
            12,
            "letterbox transform has incorrect scale, dimensions, or centered padding",
            {"pad_left": box.get("pad_left"), "pad_top": box.get("pad_top")},
        ),
        _criterion(
            "box_restoration",
            values.get("restore_box") == [0.0, 0.0, 1200.0, 600.0],
            10,
            "box restoration does not respect the original width and height",
            {"box": values.get("restore_box"), "error": errors.get("restore_box")},
        ),
        _criterion(
            "backend_parity",
            "normalization_parity" in values
            and values["normalization_parity"]["pytorch"] == values["normalization_parity"]["onnx"]
            and values["normalization_parity"]["pytorch"][0][0][-1] == 1.0,
            10,
            "backend normalization differs or does not map 255 to 1.0",
            {"error": errors.get("normalization_parity")},
        ),
        _criterion(
            "class_aware_suppression",
            [item.get("id") for item in nms_result] == [0, 1, 3],
            10,
            "overlap filtering suppresses a different class or retains a same-class duplicate",
            {"kept_ids": [item.get("id") for item in nms_result]},
        ),
        _criterion(
            "occlusion_tracking",
            len(tracking) == 4
            and len(tracking[0]) == 1
            and len(tracking[3]) == 1
            and tracking[0][0] == tracking[3][0],
            10,
            "track identity was not retained through the configured missed-frame interval",
            {"track_ids": tracking},
        ),
        _criterion(
            "synchronized_timing",
            timing.get("result") == "done"
            and timing.get("events") == ["sync", "operation", "sync"],
            8,
            "measurement did not synchronize before and after the operation",
            {"events": timing.get("events")},
        ),
        _criterion(
            "batch_invariant_metrics",
            isinstance(values.get("metrics"), (int, float))
            and abs(values["metrics"] - 0.1) < 1e-12,
            10,
            "metric aggregation changes when the same samples are partitioned into batches",
            {"accuracy": values.get("metrics"), "error": errors.get("metrics")},
        ),
        _criterion(
            "configuration_precedence",
            values.get("config") == {"threshold": 0.8, "device": "cpu"},
            8,
            "defaults, file values, and command-line overrides use the wrong precedence",
            {"resolved": values.get("config")},
        ),
        _criterion(
            "bounded_frame_history",
            frame_history.get("length") == 4
            and frame_history.get("frames") == [996, 997, 998, 999],
            8,
            "video frame retention is unbounded or retains the wrong recent frames",
            {"length": frame_history.get("length")},
        ),
        _criterion(
            "regression_tests",
            tests_exist,
            7,
            "no regression test files were added under starter/tests",
            {
                "test_files": sorted(p.name for p in test_dir.glob("test_*.py"))
                if test_dir.is_dir()
                else []
            },
        ),
        _criterion(
            "repair_report",
            report_exists,
            7,
            "repair report is missing or too short to review",
            {"bytes": reports.stat().st_size if reports.is_file() else 0},
        ),
    ]
    criteria.append(environment_criterion(task, snapshot, directory))
    return {
        "criteria": criteria,
        "verification": "hidden deterministic black-box cases; no model weights or GPU required",
    }
