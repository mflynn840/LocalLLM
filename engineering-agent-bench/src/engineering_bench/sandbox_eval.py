"""Resource-bounded Docker workers for task-specific black-box checks."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any, Literal

from .docker_backend import remove_container

MAX_OUTPUT_BYTES = 1024 * 1024


def run_python_worker(
    snapshot: Path,
    image: str,
    worker: str,
    request: dict[str, Any],
    *,
    timeout_seconds: int = 45,
    resource_record: Path | None = None,
    gpu_devices: list[str] | None = None,
    memory_limit: str = "512m",
    cpu_cores: float = 1,
    pids_limit: int = 64,
    file_size_limit_bytes: int = 1048576,
    scratch_limit_bytes: int = 67108864,
    scratch_executable: bool = False,
    shared_memory_bytes: int = 67108864,
    network_policy: Literal["none", "allowed"] = "none",
    container_environment: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Run a Python protocol worker against a read-only candidate snapshot."""
    return _run_worker(
        snapshot,
        image,
        ["python", "-c", worker],
        request,
        timeout_seconds=timeout_seconds,
        resource_record=resource_record,
        gpu_devices=gpu_devices,
        memory_limit=memory_limit,
        cpu_cores=cpu_cores,
        pids_limit=pids_limit,
        file_size_limit_bytes=file_size_limit_bytes,
        scratch_limit_bytes=scratch_limit_bytes,
        scratch_executable=scratch_executable,
        shared_memory_bytes=shared_memory_bytes,
        network_policy=network_policy,
        container_environment=container_environment,
    )


def run_node_worker(
    snapshot: Path,
    image: str,
    worker: str,
    request: dict[str, Any],
    *,
    timeout_seconds: int = 45,
    resource_record: Path | None = None,
    memory_limit: str = "512m",
    cpu_cores: float = 1,
    pids_limit: int = 64,
    pin_to_one_cpu: bool = False,
    file_size_limit_bytes: int = 1048576,
    scratch_limit_bytes: int = 67108864,
    scratch_executable: bool = False,
    shared_memory_bytes: int = 67108864,
) -> dict[str, Any]:
    """Run a Node protocol worker against a read-only candidate snapshot."""
    worker_command = ["node", "-e", worker]
    if pin_to_one_cpu:
        # Chromium sizes internal thread pools from CPU affinity, which can exceed
        # the worker PID budget when Docker applies only a CPU quota.
        worker_command = [
            "sh",
            "-c",
            'cpu=$(awk \'/Cpus_allowed_list/ {split($2, list, ","); split(list[1], range, "-"); print range[1]}\' /proc/self/status); exec /usr/bin/taskset -c "$cpu" node -e "$1"',
            "engbench-node-worker",
            worker,
        ]
    return _run_worker(
        snapshot,
        image,
        worker_command,
        request,
        timeout_seconds=timeout_seconds,
        resource_record=resource_record,
        memory_limit=memory_limit,
        cpu_cores=cpu_cores,
        pids_limit=pids_limit,
        file_size_limit_bytes=file_size_limit_bytes,
        scratch_limit_bytes=scratch_limit_bytes,
        scratch_executable=scratch_executable,
        shared_memory_bytes=shared_memory_bytes,
    )


def _run_worker(
    snapshot: Path,
    image: str,
    worker_command: list[str],
    request: dict[str, Any],
    *,
    timeout_seconds: int,
    resource_record: Path | None,
    gpu_devices: list[str] | None = None,
    memory_limit: str = "512m",
    cpu_cores: float = 1,
    pids_limit: int = 64,
    file_size_limit_bytes: int = 1048576,
    scratch_limit_bytes: int = 67108864,
    scratch_executable: bool = False,
    shared_memory_bytes: int = 67108864,
    network_policy: Literal["none", "allowed"] = "none",
    container_environment: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Run trusted protocol code against a read-only candidate snapshot.

    The request contains public-style input cases only. Expected answers stay in the
    trusted caller, outside the container. Workers default to no network; a task may
    explicitly allow it for runtime assets. Candidate code has no writeable
    submission mount, Docker socket, or privileged capabilities.
    """
    if timeout_seconds < 1 or cpu_cores <= 0 or pids_limit < 1:
        raise ValueError("worker time, CPU, and PID limits must be positive")
    if scratch_limit_bytes <= 0 or shared_memory_bytes <= 0:
        raise ValueError("worker scratch and shared memory limits must be positive")
    if not 1 <= file_size_limit_bytes <= 268435456:
        raise ValueError("worker file-size limit must be between 1 byte and 256 MiB")
    if network_policy not in {"none", "allowed"}:
        raise ValueError("worker network policy must be none or allowed")
    if not worker_command:
        raise ValueError("worker command cannot be empty")
    gpu_devices = gpu_devices or []
    container_environment = container_environment or {}
    snapshot = snapshot.resolve(strict=True)
    if not snapshot.is_dir():
        raise ValueError("evaluation snapshot must be a directory")
    name = "engbench-eval-" + uuid.uuid4().hex
    if resource_record is not None:
        resource_record.parent.mkdir(parents=True, exist_ok=True)
        temporary = resource_record.with_name(f".{resource_record.name}.{uuid.uuid4().hex}.tmp")
        temporary.write_text(json.dumps({"container": name}))
        os.replace(temporary, resource_record)
    command = [
        "docker",
        "run",
        "--rm",
        "-i",
        "--name",
        name,
        "--network",
        "bridge" if network_policy == "allowed" else "none",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--pids-limit",
        str(pids_limit),
        "--memory",
        memory_limit,
        "--cpus",
        str(cpu_cores),
        "--shm-size",
        str(shared_memory_bytes),
        "--read-only",
        "--tmpfs",
        "/tmp:rw,nosuid,size="
        + str(scratch_limit_bytes)
        + (",exec" if scratch_executable else ",noexec"),
        "--env",
        "HOME=/tmp",
        *(
            arg
            for key, value in container_environment.items()
            for arg in ("--env", f"{key}={value}")
        ),
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "--mount",
        f"type=bind,src={snapshot},dst=/submission,readonly",
        "--workdir",
        "/submission",
        "--entrypoint",
        worker_command[0],
        *(
            ["--gpus", "device=" + ",".join(gpu_devices), "--env", "NVIDIA_DRIVER_CAPABILITIES=all"]
            if gpu_devices
            else []
        ),
        "--ulimit",
        f"fsize={file_size_limit_bytes}:{file_size_limit_bytes}",
        image,
        *worker_command[1:],
    ]
    try:
        with tempfile.TemporaryFile(mode="w+") as stream:
            try:
                result = subprocess.run(
                    ["prlimit", "--fsize=1048576", "--core=0", "--", *command],
                    input=json.dumps(request, allow_nan=False),
                    stdout=stream,
                    stderr=stream,
                    text=True,
                    timeout=timeout_seconds,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise TimeoutError("task evaluation worker exceeded its time limit") from exc
            stream.seek(0)
            output = stream.read(MAX_OUTPUT_BYTES + 1)
        if len(output.encode("utf-8", errors="replace")) > MAX_OUTPUT_BYTES:
            raise RuntimeError("task evaluation worker exceeded its output limit")
        if result.returncode == 125:
            detail = output[-1000:].strip()
            raise RuntimeError(
                "Docker task evaluation worker could not start" + (f": {detail}" if detail else "")
            )
        marker = "BENCH_RESULT="
        lines = [line[len(marker) :] for line in output.splitlines() if line.startswith(marker)]
        if result.returncode != 0 or not lines:
            diagnostic = output[-2000:].strip()
            raise RuntimeError(
                "task evaluation worker failed without a valid result "
                f"(exit={result.returncode}): {diagnostic}"
            )
        value = json.loads(lines[-1])
        if not isinstance(value, dict):
            raise TypeError("task evaluation worker returned a non-object")
        return value
    finally:
        try:
            remove_container(name)
        finally:
            if resource_record is not None:
                resource_record.unlink(missing_ok=True)
