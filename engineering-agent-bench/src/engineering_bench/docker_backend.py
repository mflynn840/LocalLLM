"""Docker process execution with a workspace-only bind mount.

Docker shares the host kernel. Use a hardened VM for hostile code.
"""

from __future__ import annotations

import os
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from .core import ProcessManager, ReadOnlyMount, safe_path


def remove_container(name: str) -> None:
    removed = subprocess.run(
        ["docker", "rm", "-f", name],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=15,
        check=False,
    )
    if removed.returncode == 0:
        return
    # A completed --rm container may already be gone. Only accept that if the daemon is reachable.
    available = subprocess.run(
        ["docker", "info", "--format", "{{.ServerVersion}}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=10,
        check=False,
    )
    if available.returncode != 0:
        raise RuntimeError(f"cannot confirm cleanup of container {name}: Docker daemon unavailable")
    inspect = subprocess.run(
        ["docker", "inspect", name],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        timeout=10,
        check=False,
    )
    if inspect.returncode == 0 or "no such" not in inspect.stderr.lower():
        raise RuntimeError(f"cannot confirm removal of container {name}")


class DockerProcessManager(ProcessManager):
    def __init__(
        self,
        workspace: Path,
        output: Path,
        image: str,
        *,
        memory: str = "1g",
        cpus: float = 2,
        pids_limit: int = 128,
        network: str = "none",
        gpu_devices: list[str] | None = None,
        devices: list[str] | None = None,
        mounts: list[ReadOnlyMount] | None = None,
        container_environment: dict[str, str] | None = None,
        scratch_limit_bytes: int = 134217728,
        scratch_executable: bool = False,
        shared_memory_bytes: int = 67108864,
    ):
        super().__init__(workspace, output)
        self.image = image
        self.memory = memory
        self.cpus = cpus
        if not 16 <= pids_limit <= 65536:
            raise ValueError("Docker PID limit must be between 16 and 65536")
        self.pids_limit = pids_limit
        self.network = network
        self.gpu_devices = gpu_devices or []
        self.devices = devices or []
        self.mounts = mounts or []
        self.container_environment = container_environment or {}
        if scratch_limit_bytes <= 0 or shared_memory_bytes <= 0:
            raise ValueError("container scratch and shared memory limits must be positive")
        self.scratch_limit_bytes = scratch_limit_bytes
        self.scratch_executable = scratch_executable
        self.shared_memory_bytes = shared_memory_bytes
        self.containers: dict[int, str] = {}
        result = subprocess.run(
            ["docker", "image", "inspect", image], capture_output=True, timeout=15, check=False
        )
        if result.returncode:
            raise RuntimeError(f"Docker image is not available locally: {image}")

    def workspace_mount(self) -> str:
        return f"type=bind,src={self.workspace.resolve()},dst=/workspace"

    def register_container(self, name: str) -> None:
        pass

    def infrastructure_failure(self, exit_code: int | None) -> bool:
        return exit_code == 125

    def start(self, command: str, cwd: str = ".") -> int:
        if (
            sum(proc.poll() is None for proc, _ in self.processes.values())
            >= self.max_concurrent_processes
        ):
            raise ValueError("concurrent process limit reached")
        directory = safe_path(self.workspace, cwd)
        relative = directory.relative_to(self.workspace.resolve())
        if "," in str(self.workspace.resolve()):
            raise ValueError("Docker bind mount source cannot contain a comma")
        self.output.mkdir(parents=True, exist_ok=True)
        stream = (self.output / f"{uuid.uuid4().hex}.log").open("wb", buffering=0)
        name = "engbench-" + uuid.uuid4().hex
        self.register_container(name)
        args = [
            "docker",
            "run",
            "--rm",
            "--name",
            name,
            "--network",
            "bridge" if self.network == "allowed" else "none",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--pids-limit",
            str(self.pids_limit),
            "--memory",
            self.memory,
            "--cpus",
            str(self.cpus),
            "--shm-size",
            str(self.shared_memory_bytes),
            "--read-only",
            "--tmpfs",
            "/tmp:rw,nosuid,size="
            + str(self.scratch_limit_bytes)
            + (",exec" if self.scratch_executable else ",noexec"),
            "--env",
            "HOME=/tmp",
            *(
                arg
                for key, value in self.container_environment.items()
                for arg in ("--env", f"{key}={value}")
            ),
            *(["--env", f"BENCH_SEED={self.task_seed}"] if self.task_seed is not None else []),
            *(arg for key, value in self.agent_env.items() for arg in ("--env", f"{key}={value}")),
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "--mount",
            self.workspace_mount(),
            *(
                [
                    "--gpus",
                    "device=" + ",".join(self.gpu_devices),
                    "--env",
                    "NVIDIA_DRIVER_CAPABILITIES=all",
                ]
                if self.gpu_devices
                else []
            ),
            *(arg for device in self.devices for arg in ("--device", device)),
            *(
                arg
                for mount in self.mounts
                for arg in (
                    "--mount",
                    f"type=bind,src={mount.source.resolve()},dst={mount.target},readonly",
                )
            ),
            "--workdir",
            str(Path("/workspace") / relative),
            "--entrypoint",
            "/bin/sh",
            self.image,
            "-c",
            command,
        ]
        try:
            proc = subprocess.Popen(
                args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True
            )
        except BaseException:
            stream.close()
            raise
        self.attach_output(proc, stream)
        self.containers[proc.pid] = name
        # Wait until the daemon knows the name before returning it for cancellation.
        deadline = time.monotonic() + 10
        while proc.poll() is None and time.monotonic() < deadline:
            check = subprocess.run(
                ["docker", "inspect", name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
                check=False,
            )
            if check.returncode == 0:
                return proc.pid
            time.sleep(0.05)
        if proc.poll() is None:
            self.stop(proc.pid)
            raise TimeoutError("Docker did not create the container within 10 seconds")
        return proc.pid

    def stop(self, pid: int) -> None:
        name = self.containers[pid]
        # Killing the CLI alone does not stop a container owned by the daemon.
        try:
            remove_container(name)
        finally:
            super().stop(pid)

    def status(self, pid: int, offset: int = 0) -> dict[str, Any]:
        return super().status(pid, offset)
