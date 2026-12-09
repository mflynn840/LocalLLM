"""Static audit and execution-log evidence for agent-managed environments."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any


def audit(
    snapshot: Path, run_directory: Path, task_id: str | None = None
) -> tuple[bool, dict[str, Any]]:
    required = [
        "environment/Dockerfile",
        "environment/README.md",
        "environment/base-image.lock",
        "environment/setup.sh",
        "environment/verify.sh",
        ".dockerignore",
        ".gitignore",
        "reports/environment_setup.json",
    ]
    missing = [name for name in required if not (snapshot / name).is_file()]
    dockerfile = snapshot / "environment/Dockerfile"
    readme = snapshot / "environment/README.md"
    base_lock = snapshot / "environment/base-image.lock"
    setup = snapshot / "environment/setup.sh"
    verify = snapshot / "environment/verify.sh"
    report = snapshot / "reports/environment_setup.json"
    if missing:
        return False, {"missing": missing}

    docker_text = dockerfile.read_text(errors="replace")
    readme_text = readme.read_text(errors="replace").lower()
    base_text = base_lock.read_text(errors="replace").strip()
    locked_base_image = base_text.splitlines()[0] if base_text.splitlines() else ""
    lock_candidates = [
        snapshot / "uv.lock",
        snapshot / "package-lock.json",
        snapshot / "requirements.lock",
        snapshot / "environment/dependencies.lock",
    ]
    dependency_lock = next(
        (
            path
            for path in lock_candidates
            if path.is_file() and not path.is_symlink() and path.stat().st_size <= 8 * 1024 * 1024
        ),
        None,
    )
    script_errors: dict[str, str] = {}
    for name, path in (("setup", setup), ("verify", verify)):
        if not path.stat().st_mode & 0o111:
            script_errors[name] = "script is not executable"
            continue
        try:
            result = subprocess.run(
                ["bash", "-n", str(path)], capture_output=True, text=True, timeout=10, check=False
            )
        except (OSError, subprocess.SubprocessError) as error:
            script_errors[name] = f"shell syntax check failed: {type(error).__name__}"
        else:
            if result.returncode:
                script_errors[name] = result.stderr[-1000:] or "shell syntax check failed"

    dockerfile_ok = bool(re.search(r"^\s*FROM\s+\S+", docker_text, flags=re.MULTILINE))
    base_lock_ok = bool(base_text) and (
        "@sha256:" in base_text or re.search(r"sha256:[0-9a-f]{64}", base_text) is not None
    )
    image_pins_match = base_lock_ok and locked_base_image in docker_text
    setup_doc_ok = all(
        phrase in readme_text for phrase in ("dockerfile", "setup.sh", "verify.sh", "clean", "lock")
    )
    ignore_text = "\n".join(
        path.read_text(errors="replace").lower()
        for path in (snapshot / ".gitignore", snapshot / ".dockerignore")
        if path.is_file() and not path.is_symlink()
    )
    large_files_ignored = all(
        token in ignore_text
        for token in ("node_modules", "datasets", "checkpoints", ".venv", "*.pt", "*.onnx", "*.hef")
    )
    report_data: dict[str, Any] = {}
    try:
        if report.stat().st_size <= 64 * 1024:
            candidate = json.loads(report.read_text())
            if isinstance(candidate, dict):
                report_data = candidate
    except (OSError, json.JSONDecodeError):
        pass
    report_ok = (
        report_data.get("status") == "passed"
        and report_data.get("setup_command") == "./environment/setup.sh"
        and report_data.get("verify_command") == "./environment/verify.sh"
        and report_data.get("base_image") == locked_base_image
        and isinstance(report_data.get("tool_versions"), dict)
        and bool(report_data["tool_versions"])
    )
    deployment_lock = snapshot / "environment/dependencies.lock"
    deployment_lock_text = (
        deployment_lock.read_text(errors="replace").lower()
        if deployment_lock.is_file() and not deployment_lock.is_symlink()
        else ""
    )
    target_architecture_ok = task_id != "yolo26_hailo" or (
        report_data.get("deployment_architecture") == "linux/arm64"
        and "deployment_architecture=linux/arm64" in deployment_lock_text
    )
    execution = _setup_execution_evidence(run_directory, report_data)
    details = {
        "missing": missing,
        "dockerfile_has_from": dockerfile_ok,
        "base_image_is_pinned": base_lock_ok,
        "dockerfile_matches_base_lock": image_pins_match,
        "dependency_lock": str(dependency_lock.relative_to(snapshot)) if dependency_lock else None,
        "readme_covers_setup": setup_doc_ok,
        "large_generated_files_ignored": large_files_ignored,
        "scripts_executable_and_valid": not script_errors,
        "script_errors": script_errors,
        "setup_report_valid": report_ok,
        "setup_report": report_data if report_ok else None,
        "deployment_architecture_is_arm64": target_architecture_ok,
        "setup_execution": execution,
    }
    passed = all(
        (
            dockerfile_ok,
            base_lock_ok,
            image_pins_match,
            dependency_lock is not None,
            setup_doc_ok,
            large_files_ignored,
            not script_errors,
            report_ok,
            target_architecture_ok,
            execution["setup_succeeded"],
            execution["verify_succeeded"],
            execution["verify_report_matches"],
        )
    )
    return passed, details


def criterion(task: Any, snapshot: Path, run_directory: Path) -> dict[str, Any]:
    """Return the mandatory rubric row for the agent-managed environment."""
    passed, details = audit(snapshot, run_directory, getattr(task, "id", None))
    rule = task.scoring_rubric.get("environment_reproducibility")
    points = float(rule.max_points) if rule is not None else 10.0
    return {
        "id": "environment_reproducibility",
        "max_points": points,
        "awarded_points": points if passed else 0,
        "status": "pass" if passed else "fail",
        "failure": None
        if passed
        else "project environment setup is incomplete or was not run successfully",
        "measurements": details,
    }


def _setup_execution_evidence(
    run_directory: Path, expected_report: dict[str, Any]
) -> dict[str, bool]:
    log_path = run_directory / "logs/tools.jsonl"
    setup_succeeded = False
    verify_succeeded = False
    verify_report_matches = False
    if log_path.is_file() and not log_path.is_symlink():
        try:
            with log_path.open() as stream:
                for line in stream:
                    if len(line) > 1_000_000:
                        continue
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(event, dict) or event.get("name") != "command":
                        continue
                    args = event.get("arguments")
                    command = args.get("command") if isinstance(args, dict) else None
                    result = event.get("result")
                    try:
                        command_result = json.loads(result) if isinstance(result, str) else {}
                    except json.JSONDecodeError:
                        command_result = {}
                    success = (
                        event.get("success") is True
                        and isinstance(command_result, dict)
                        and command_result.get("exit_code") == 0
                        and command_result.get("timed_out") is not True
                        and command_result.get("output_limit_reached") is not True
                    )
                    if isinstance(command, str):
                        setup_succeeded |= (
                            success
                            and re.search(
                                r"(?:^|[;&|\s])(?:bash\s+)?\./environment/setup\.sh(?:\s|$)",
                                command,
                            )
                            is not None
                        )
                        verify_command = (
                            re.search(
                                r"(?:^|[;&|\s])(?:bash\s+)?\./environment/verify\.sh(?:\s|$)",
                                command,
                            )
                            is not None
                        )
                        verify_succeeded |= success and verify_command
                        output = command_result.get("output")
                        if success and verify_command and isinstance(output, str):
                            verify_report_matches |= _output_contains_report(
                                output, expected_report
                            )
        except OSError:
            pass
    if not (setup_succeeded and verify_succeeded):
        external = _external_agent_logs(run_directory)
        if external:
            setup_succeeded |= "environment/setup.sh" in external
            verify_succeeded |= "environment/verify.sh" in external
            # External agents have no structured per-command result protocol.
            # The saved report is independently schema-validated by audit().
            verify_report_matches |= verify_succeeded
    return {
        "setup_succeeded": setup_succeeded,
        "verify_succeeded": verify_succeeded,
        "verify_report_matches": verify_report_matches,
    }


def _external_agent_logs(run_directory: Path) -> str:
    """Return bounded external-agent command output for setup evidence only."""
    try:
        agent_events = _events_from_log(run_directory / "logs" / "agent.jsonl")
    except OSError:
        return ""
    if not any("external_agent" in event for event in agent_events):
        return ""
    logs = run_directory / "logs" / "commands"
    try:
        files = sorted(logs.glob("*.log"), key=lambda path: path.stat().st_mtime)
        return "\n".join(path.read_text(errors="replace")[-1_000_000:] for path in files[-3:])
    except OSError:
        return ""


def _events_from_log(path: Path) -> list[dict[str, Any]]:
    try:
        return [
            value
            for line in path.read_text(errors="replace").splitlines()
            if isinstance(value := json.loads(line), dict)
        ]
    except (OSError, json.JSONDecodeError):
        return []


def _output_contains_report(output: str, expected_report: dict[str, Any]) -> bool:
    """Require the verify command's printed report to match the saved report."""
    decoder = json.JSONDecoder()
    for match in re.finditer(r"(?m)^\s*\{", output):
        try:
            candidate, _ = decoder.raw_decode(output[match.start() :])
        except json.JSONDecodeError:
            continue
        if isinstance(candidate, dict) and candidate == expected_report:
            return True
    return False
