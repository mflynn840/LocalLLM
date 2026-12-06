from __future__ import annotations

import json
from pathlib import Path

from engineering_bench.environment_contract import audit


def valid_snapshot(root: Path) -> Path:
    snapshot = root / "submission"
    environment = snapshot / "environment"
    environment.mkdir(parents=True)
    (snapshot / ".dockerignore").write_text(
        ".venv\nnode_modules\ndatasets\ncheckpoints\n*.pt\n*.onnx\n*.hef\n"
    )
    (snapshot / ".gitignore").write_text(
        ".venv/\nnode_modules/\ndatasets/\ncheckpoints/\n*.pt\n*.onnx\n*.hef\n"
    )
    base_image = "python:3.12-slim@sha256:" + "a" * 64
    (environment / "base-image.lock").write_text(base_image + "\n")
    (environment / "Dockerfile").write_text(f"FROM {base_image}\nWORKDIR /workspace\n")
    (environment / "README.md").write_text(
        "Read the Dockerfile and lock before a clean setup. Run setup.sh and verify.sh."
    )
    (environment / "dependencies.lock").write_text("python=3.12\n")
    for name in ("setup.sh", "verify.sh"):
        path = environment / name
        path.write_text("#!/usr/bin/env bash\nset -euo pipefail\n")
        path.chmod(0o755)
    report = {
        "status": "passed",
        "setup_command": "./environment/setup.sh",
        "verify_command": "./environment/verify.sh",
        "base_image": base_image,
        "tool_versions": {"python": "3.12.1"},
    }
    (snapshot / "reports").mkdir()
    (snapshot / "reports/environment_setup.json").write_text(json.dumps(report))
    return snapshot


def write_successful_execution_log(run_directory: Path, report: dict) -> None:
    log = run_directory / "logs/tools.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for command in ("./environment/setup.sh", "./environment/verify.sh"):
        rows.append(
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
        )
    log.write_text("\n".join(rows) + "\n")


def test_environment_audit_requires_pins_and_both_successful_commands(tmp_path):
    snapshot = valid_snapshot(tmp_path)
    report = json.loads((snapshot / "reports/environment_setup.json").read_text())
    write_successful_execution_log(tmp_path / "run", report)

    passed, details = audit(snapshot, tmp_path / "run")

    assert passed
    assert details["dockerfile_matches_base_lock"]
    assert details["setup_execution"] == {
        "setup_succeeded": True,
        "verify_succeeded": True,
        "verify_report_matches": True,
    }


def test_environment_audit_rejects_stale_report_or_missing_run_evidence(tmp_path):
    snapshot = valid_snapshot(tmp_path)
    report = json.loads((snapshot / "reports/environment_setup.json").read_text())
    report["base_image"] = "python:latest"
    (snapshot / "reports/environment_setup.json").write_text(json.dumps(report))
    write_successful_execution_log(tmp_path / "run", report)

    passed, details = audit(snapshot, tmp_path / "run")

    assert not passed
    assert not details["setup_report_valid"]
    assert details["setup_execution"]["setup_succeeded"]


def test_environment_audit_rejects_unrun_verify_script(tmp_path):
    snapshot = valid_snapshot(tmp_path)
    report = json.loads((snapshot / "reports/environment_setup.json").read_text())
    write_successful_execution_log(tmp_path / "run", report)
    log_path = tmp_path / "run/logs/tools.jsonl"
    log_path.write_text(log_path.read_text().splitlines()[0] + "\n")

    passed, details = audit(snapshot, tmp_path / "run")

    assert not passed
    assert details["setup_execution"] == {
        "setup_succeeded": True,
        "verify_succeeded": False,
        "verify_report_matches": False,
    }


def test_hailo_environment_requires_arm64_target_in_report_and_lock(tmp_path):
    snapshot = valid_snapshot(tmp_path)
    (snapshot / "environment/dependencies.lock").write_text(
        "compiler_architecture=linux/amd64\ndeployment_architecture=linux/arm64\n"
    )
    report_path = snapshot / "reports/environment_setup.json"
    report = json.loads(report_path.read_text())
    report["deployment_architecture"] = "linux/arm64"
    report_path.write_text(json.dumps(report))
    write_successful_execution_log(tmp_path / "run", report)

    passed, details = audit(snapshot, tmp_path / "run", "yolo26_hailo")

    assert passed
    assert details["deployment_architecture_is_arm64"]

    report["deployment_architecture"] = "linux/amd64"
    report_path.write_text(json.dumps(report))
    passed, details = audit(snapshot, tmp_path / "run", "yolo26_hailo")
    assert not passed
    assert not details["deployment_architecture_is_arm64"]
