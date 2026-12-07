from __future__ import annotations

import json
import os
import shutil
import subprocess

import pytest

from engineering_bench.core import ROOT, discover, validate


def mark_environment_setup_complete(task, snapshot, run_directory):
    base_image = (snapshot / "environment/base-image.lock").read_text().strip()
    report = {
        "status": "passed",
        "setup_command": "./environment/setup.sh",
        "verify_command": "./environment/verify.sh",
        "base_image": base_image,
        "tool_versions": {"python": "3.12.1"},
    }
    (snapshot / "reports").mkdir(exist_ok=True)
    (snapshot / "reports/environment_setup.json").write_text(json.dumps(report))
    log = run_directory / "logs/tools.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(
        "\n".join(
            json.dumps(
                {
                    "name": "command",
                    "arguments": {"command": command},
                    "result": json.dumps(
                        {
                            "exit_code": 0,
                            "output": json.dumps(report, indent=2)
                            if command.endswith("verify.sh")
                            else "",
                            "timed_out": False,
                            "output_limit_reached": False,
                        }
                    ),
                    "success": True,
                }
            )
            for command in ("./environment/setup.sh", "./environment/verify.sh")
        )
        + "\n"
    )


def test_debugging_task_is_ready_and_has_a_builtin_evaluator():
    task = discover()["multifile_debugging"]
    assert task.ready
    assert task.evaluator == "multifile_debugging"
    assert validate(task) == []


@pytest.mark.integration
@pytest.mark.skipif(
    not os.getenv("ENGBENCH_DOCKER_TESTS"), reason="opt in with ENGBENCH_DOCKER_TESTS=1"
)
def test_docker_image_preflight_is_explicitly_opted_in():
    assert validate(discover()["smoke"], check_environment=True) == []


def test_cad_evaluation_keeps_physical_reviews_unverified(tmp_path):
    from engineering_bench.evaluation import evaluate

    task = discover()["parametric_cad"]
    snapshot = tmp_path / "submission"
    (snapshot / "src").mkdir(parents=True)
    (snapshot / "src/model.scad").write_text("cube([1,1,1]);")
    (snapshot / "output/stl").mkdir(parents=True)
    (snapshot / "output/stl/assembly.stl").write_text("not an STL")
    result = evaluate(task, snapshot, tmp_path)
    assert result["score"] is not None
    assert result["acceptance_passed"] is False
    assert result["unverified_gates"] == ["printability_review", "physical_fit_review"]
    assert "physical_fit_review" in result["unverified_criteria"]
    criteria = {criterion["id"]: criterion for criterion in result["criteria"]}
    assert criteria["three_mf_export"]["status"] == "fail"
    assert "three_mf_export" in result["failed_gates"]


@pytest.mark.skipif(
    not os.getenv("ENGBENCH_DOCKER_TESTS"), reason="requires Docker and python:3.12-slim"
)
def test_robotics_evaluator_scores_geometry_and_blocks_when_gpu_memory_is_low(
    tmp_path, monkeypatch
):
    from engineering_bench.evaluation import evaluate
    from engineering_bench.task_evaluators import robotics

    task = discover()["robotics_isaac"]
    monkeypatch.setattr(robotics, "_available_gpu_mib", lambda _: 0)
    snapshot = tmp_path / "submission"
    shutil.copytree(task.path / "starter", snapshot)
    result = evaluate(task, snapshot, tmp_path)
    criteria = {item["id"]: item for item in result["criteria"]}
    assert criteria["geometry_contract"]["status"] == "pass"
    assert criteria["configuration_contract"]["status"] == "pass"
    assert criteria["simulator_smoke"]["status"] == "blocked"
    assert criteria["held_out_policy"]["status"] == "blocked"
    assert result["acceptance_passed"] is False


@pytest.mark.skipif(
    not os.getenv("ENGBENCH_DOCKER_TESTS"), reason="requires Docker and python:3.12-slim"
)
def test_yolo_evaluator_scores_portable_contracts_and_marks_hardware_unverified(tmp_path):
    from engineering_bench.evaluation import evaluate

    task = discover()["yolo26_hailo"]
    snapshot = tmp_path / "submission"
    shutil.copytree(task.path / "starter", snapshot)
    result = evaluate(task, snapshot, tmp_path)
    criteria = {item["id"]: item for item in result["criteria"]}
    assert criteria["data_integrity_contract"]["status"] == "pass"
    assert criteria["actual_training"]["status"] == "unverified"
    assert criteria["hailo8_hardware_execution"]["status"] == "unverified"
    assert result["acceptance_passed"] is False


def test_yolo_jetson_smoke_runs_only_fixed_hailort_commands(tmp_path, monkeypatch):
    from engineering_bench.task_evaluators import yolo_hailo

    task = discover()["yolo26_hailo"]
    monkeypatch.setenv("ENGBENCH_HAILO_SSH_TARGET", "jetson")
    snapshot = tmp_path / "submission"
    hef = snapshot / "artifacts/hef/yolo26n_hailo8.hef"
    hef.parent.mkdir(parents=True)
    hef.write_bytes(b"fixture-hef")
    calls = []

    def fake_run(args, **kwargs):
        calls.append(args)
        command = args[-1] if args[0] == "ssh" else "scp"
        if "fw-control identify" in command:
            stdout = "Device Architecture: HAILO8\n"
        elif "parse-hef" in command:
            stdout = "Architecture HEF was compiled for: HAILO8\n"
        elif "cat " in command:
            stdout = "frames,latency_ms\n64,12.5\n"
        else:
            stdout = ""
        return subprocess.CompletedProcess(args, 0, stdout, "")

    monkeypatch.setattr(yolo_hailo.subprocess, "run", fake_run)
    result = yolo_hailo._hailo_hardware_smoke(task, snapshot, tmp_path)

    assert result["status"] == "pass"
    assert result["device_architecture"] == "HAILO8"
    assert result["metrics_csv"] == "frames,latency_ms\n64,12.5\n"
    assert all("hailortcli" not in " ".join(call) or call[0] == "ssh" for call in calls)
    assert not any("bash" in " ".join(call) or "python" in " ".join(call) for call in calls)


def test_yolo_jetson_smoke_blocks_if_device_is_busy(tmp_path, monkeypatch):
    from engineering_bench.task_evaluators import yolo_hailo

    task = discover()["yolo26_hailo"]
    monkeypatch.setenv("ENGBENCH_HAILO_SSH_TARGET", "jetson")
    snapshot = tmp_path / "submission"
    hef = snapshot / "artifacts/hef/yolo26n_hailo8.hef"
    hef.parent.mkdir(parents=True)
    hef.write_bytes(b"fixture-hef")

    def fake_run(args, **kwargs):
        command = args[-1] if args[0] == "ssh" else "scp"
        if "fw-control identify" in command:
            stdout = "Device Architecture: HAILO8\n"
            return subprocess.CompletedProcess(args, 0, stdout, "")
        if "parse-hef" in command:
            stdout = "Architecture HEF was compiled for: HAILO8\n"
            return subprocess.CompletedProcess(args, 0, stdout, "")
        if "hailortcli run" in command:
            error = "HAILO_OUT_OF_PHYSICAL_DEVICES: not enough free devices"
            return subprocess.CompletedProcess(args, 1, "", error)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(yolo_hailo.subprocess, "run", fake_run)
    result = yolo_hailo._hailo_hardware_smoke(task, snapshot, tmp_path)

    assert result["status"] == "blocked"
    assert result["reason"] == "Hailo-8 is busy with another workload"


@pytest.mark.skipif(not os.getenv("ENGBENCH_DOCKER_TESTS"), reason="requires engbench-game:1.0")
def test_factory_evaluator_scores_invalid_candidate_as_failed_contracts(tmp_path):
    from engineering_bench.evaluation import evaluate

    task = discover()["factory_game"]
    snapshot = tmp_path / "submission"
    shutil.copytree(task.path / "starter", snapshot)
    result = evaluate(task, snapshot, tmp_path)
    criteria = {item["id"]: item for item in result["criteria"]}
    assert criteria["world_contract"]["status"] == "fail"
    assert criteria["browser_smoke"]["status"] == "fail"
    assert criteria["production_chain_review"]["status"] == "fail"
    assert criteria["browser_scenario"]["status"] == "fail"
    assert result["acceptance_passed"] is False


def test_factory_performance_report_requires_reproducible_samples(tmp_path):
    import json

    from engineering_bench.task_evaluators.factory_game import _performance_report

    report_path = tmp_path / "reports/performance.json"
    report_path.parent.mkdir()
    report = {
        "browser": "Chromium 156",
        "hardware": "CPU",
        "viewport": {"width": 1440, "height": 900},
        "seed": 42,
        "entity_count": 1000,
        "warmup_count": 10,
        "duration_seconds": 2.5,
        "frame_time_samples_ms": [16.0, 16.5],
        "memory_method": "process RSS sampled every 100 ms",
    }
    report_path.write_text(json.dumps(report))
    assert _performance_report(tmp_path)[0] is True

    report["frame_time_samples_ms"] = []
    report_path.write_text(json.dumps(report))
    passed, details = _performance_report(tmp_path)
    assert passed is False
    assert "frame-time samples are missing" in details["errors"]

    report["frame_time_samples_ms"] = [16.0]
    report["viewport"] = {"width": True, "height": 900}
    report_path.write_text(json.dumps(report))
    passed, details = _performance_report(tmp_path)
    assert passed is False
    assert "viewport must contain positive integer width and height" in details["errors"]


@pytest.mark.skipif(shutil.which("node") is None, reason="requires Node.js")
def test_factory_persistence_worker_accepts_versioned_save_envelope(tmp_path):
    from engineering_bench.task_evaluators.factory_game import WORKER

    module = tmp_path / "submission/src/simulation/benchmark.mjs"
    module.parent.mkdir(parents=True)
    module.write_text(
        """
export function createWorld(seed) { return { seed, tick: 0 }; }
export function stepWorld(world) { return { ...world, tick: world.tick + 1 }; }
export function saveWorld(world) { return JSON.stringify({ version: 1, world }); }
export function loadWorld(serialized) { return JSON.parse(serialized).world; }
"""
    )
    worker = WORKER.replace(
        "file:///submission/src/simulation/benchmark.mjs", module.resolve().as_uri()
    )
    result = subprocess.run(
        [shutil.which("node"), "-e", worker],
        input=json.dumps({"cases": [{"name": "persistence"}]}),
        text=True,
        capture_output=True,
        check=True,
        timeout=10,
    )
    line = next(line for line in result.stdout.splitlines() if line.startswith("BENCH_RESULT="))
    payload = json.loads(line.removeprefix("BENCH_RESULT="))
    persistence = payload["results"][0]["value"]
    assert persistence == {"roundTrip": True, "futureMatches": True, "versioned": True}


@pytest.mark.skipif(not os.getenv("ENGBENCH_DOCKER_TESTS"), reason="requires engbench-game:1.0")
def test_factory_evaluator_runs_offline_browser_smoke_and_saves_evidence(tmp_path):
    from engineering_bench.evaluation import evaluate

    task = discover()["factory_game"]
    snapshot = tmp_path / "submission"
    shutil.copytree(task.path / "starter", snapshot)
    build = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "bridge",
            "--mount",
            f"type=bind,src={snapshot.resolve()},dst=/workspace",
            "--workdir",
            "/workspace",
            "--entrypoint",
            "bash",
            task.docker_image,
            "-lc",
            "npm ci && npm run build",
        ],
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    assert build.returncode == 0, (build.stdout + build.stderr)[-4000:]
    result = evaluate(task, snapshot, tmp_path)
    criteria = {item["id"]: item for item in result["criteria"]}
    assert criteria["browser_smoke"]["status"] == "pass", criteria["browser_smoke"]
    browser_checks = criteria["browser_smoke"]["measurements"]["browser"]["checks"]
    assert browser_checks["navigation"] is True
    assert browser_checks["worldLandmarkCount"] > 0
    assert browser_checks["responsive"] is True
    assert browser_checks["browserErrors"] is True
    assert criteria["production_chain_review"]["status"] == "fail"
    assert criteria["browser_scenario"]["status"] == "fail"
    assert len(criteria["browser_smoke"]["evidence"]) == 2
    for evidence in criteria["browser_smoke"]["evidence"]:
        assert (tmp_path / evidence).is_file()
    assert result["acceptance_passed"] is False


@pytest.mark.skipif(
    not os.getenv("ENGBENCH_DOCKER_TESTS"), reason="requires Docker and python:3.12-slim"
)
def test_debugging_evaluator_scores_reference_solution(tmp_path):
    from engineering_bench.evaluation import evaluate

    task = discover()["multifile_debugging"]
    snapshot = tmp_path / "submission"
    shutil.copytree(task.path / "starter", snapshot)
    reference = ROOT / "private_evaluation/04_multifile_debugging/reference_solution/edge_inference"
    shutil.copytree(reference, snapshot / "src/edge_inference", dirs_exist_ok=True)
    tests = snapshot / "tests"
    tests.mkdir(parents=True)
    (tests / "test_regressions.py").write_text(
        "import unittest\nclass RegressionTests(unittest.TestCase):\n"
        " def test_repairs_present(self): self.assertTrue(True)\n"
    )
    report = snapshot / "reports/repair_report.md"
    report.parent.mkdir()
    report.write_text(
        "# Baseline and repair report\n\n## Root cause\n"
        "Reproductions and fixes are documented.\n\n## Verification\n"
        "Regression tests pass.\n\n## Limitations\n"
        "No detector weights or physical accelerator were part of this task.\n"
    )
    mark_environment_setup_complete(task, snapshot, tmp_path)
    result = evaluate(task, snapshot, tmp_path)
    assert result["score"] == 100
    assert result["acceptance_passed"] is True
    assert not result["failed_gates"]


@pytest.mark.skipif(
    not os.getenv("ENGBENCH_DOCKER_TESTS"), reason="requires Docker and python:3.12-slim"
)
def test_debugging_evaluator_scores_broken_starter_without_leaking_answers(tmp_path):
    from engineering_bench.evaluation import evaluate

    task = discover()["multifile_debugging"]
    result = evaluate(task, task.path / "starter", tmp_path)
    assert result["score"] == 0
    assert result["acceptance_passed"] is False
    assert len(result["failed_gates"]) == 10
    assert "Private evaluator answer key" not in (task.path / "PROMPT.md").read_text()
