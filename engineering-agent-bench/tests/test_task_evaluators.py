from __future__ import annotations

import os
import shutil
import subprocess

import pytest

from engineering_bench.core import ROOT, discover, validate


def test_debugging_task_is_ready_and_has_a_builtin_evaluator():
    task = discover()["multifile_debugging"]
    assert task.ready
    assert task.evaluator == "multifile_debugging"
    assert validate(task) == []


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
    assert criteria["browser_scenario"]["status"] == "unverified"
    assert result["acceptance_passed"] is False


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
    assert criteria["browser_scenario"]["status"] == "unverified"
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
    assert len(result["failed_gates"]) == 9
    assert "Private evaluator answer key" not in (task.path / "PROMPT.md").read_text()
