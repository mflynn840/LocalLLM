"""Quota-backed Docker workspaces using a private tmpfs volume and keeper container."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any

from . import workspace_files
from .core import DOCKER_HELPER_IMAGE, Task
from .docker_backend import DockerProcessManager, remove_container

HELPER_IMAGE = DOCKER_HELPER_IMAGE


def _checked(
    args: list[str], *, data: str | None = None, timeout: float = 30
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        args, input=data, capture_output=True, text=True, timeout=timeout, check=False
    )
    if result.returncode:
        raise RuntimeError(
            f"{args[0]} operation failed ({result.returncode}): {result.stderr[-1000:]}"
        )
    return result


def cleanup_record(path: Path) -> None:
    if path.is_symlink():
        raise ValueError("refusing symbolic-link Docker resource record")
    record = json.loads(path.read_text())
    containers = record["containers"] + [record["keeper"]]
    volume = record["volume"]
    if not re.fullmatch(r"engbench-volume-[0-9a-f]{32}", volume):
        raise ValueError("invalid Docker volume name in resource record")
    if not re.fullmatch(r"engbench-keeper-[0-9a-f]{32}", record["keeper"]):
        raise ValueError("invalid keeper name in resource record")
    if any(not re.fullmatch(r"engbench-(?:keeper-)?[0-9a-f]{32}", name) for name in containers):
        raise ValueError("invalid container name in resource record")
    for name in containers:
        remove_container(name)
    result = subprocess.run(
        ["docker", "volume", "rm", "-f", volume],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=15,
        check=False,
    )
    if result.returncode:
        daemon = subprocess.run(
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
        )
        probe = subprocess.run(
            ["docker", "volume", "inspect", volume],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
            check=False,
        )
        if daemon.returncode or probe.returncode == 0 or "no such" not in probe.stderr.lower():
            raise RuntimeError(f"cannot confirm cleanup of Docker volume {volume}")
    path.unlink()


def cleanup_orphans(output: Path) -> None:
    for record in output.glob("*/.docker-resources.json"):
        cleanup_record(record)
    for record in output.glob("*/.evaluation-resources.json"):
        if record.is_symlink():
            raise ValueError("refusing symbolic-link evaluator resource record")
        data = json.loads(record.read_text())
        name = data.get("container")
        if not isinstance(name, str) or not re.fullmatch(r"engbench-eval-[0-9a-f]{32}", name):
            raise ValueError("invalid evaluator container resource record")
        remove_container(name)
        record.unlink()


class DockerVolumeManager(DockerProcessManager):
    def __init__(self, task: Task, workspace: Path, output: Path):
        super().__init__(
            workspace,
            output,
            task.docker_image,
            memory=task.memory_limit,
            cpus=task.cpu_cores,
            network=task.network_policy,
            gpu_devices=task.gpu_devices,
            devices=task.device_paths,
            mounts=task.read_only_mounts,
            container_environment={
                **task.container_environment_values,
                **{
                    name: os.environ[name]
                    for name in task.container_environment
                    if name in os.environ
                },
            },
            scratch_limit_bytes=task.scratch_limit_bytes,
            scratch_executable=task.scratch_executable,
            shared_memory_bytes=task.shared_memory_bytes,
        )
        uid = uuid.uuid4().hex
        self.volume = "engbench-volume-" + uid
        self.keeper = "engbench-keeper-" + uid
        self.record_path = output.parent / ".docker-resources.json"
        self.record: dict[str, Any] = {
            "volume": self.volume,
            "keeper": self.keeper,
            "containers": [],
        }
        self._save()
        try:
            _checked(
                [
                    "docker",
                    "volume",
                    "create",
                    "--driver",
                    "local",
                    "--opt",
                    "type=tmpfs",
                    "--opt",
                    "device=tmpfs",
                    "--opt",
                    f"o=size={task.max_disk_bytes},mode=0777",
                    self.volume,
                ]
            )
            _checked(
                [
                    "docker",
                    "run",
                    "-d",
                    "--name",
                    self.keeper,
                    "--network",
                    "none",
                    "--read-only",
                    "--cap-drop",
                    "ALL",
                    "--security-opt",
                    "no-new-privileges",
                    "--pids-limit",
                    "32",
                    "--memory",
                    "128m",
                    "--user",
                    f"{os.getuid()}:{os.getgid()}",
                    "--mount",
                    self.workspace_mount(),
                    HELPER_IMAGE,
                    "sleep",
                    "infinity",
                ]
            )
            _checked(
                [
                    "docker",
                    "cp",
                    "-a",
                    str(workspace.resolve()) + "/.",
                    self.keeper + ":/workspace",
                ],
                timeout=120,
            )
            # Docker may reset the tmpfs root mode while copying an empty directory.
            _checked(["docker", "exec", "-u", "0", self.keeper, "chmod", "1777", "/workspace"])
        except Exception:  # noqa: BLE001 - ensure cleanup after any initialization failure
            try:
                cleanup_record(self.record_path)
            finally:
                raise

    def _save(self) -> None:
        temp = self.record_path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.record))
        os.replace(temp, self.record_path)

    def workspace_mount(self) -> str:
        return f"type=volume,src={self.volume},dst=/workspace,volume-nocopy"

    def register_container(self, name: str) -> None:
        self.record["containers"].append(name)
        self._save()

    def stop(self, pid: int) -> None:
        name = self.containers[pid]
        super().stop(pid)
        if name in self.record["containers"]:
            self.record["containers"].remove(name)
            self._save()

    def _file_op(self, action: str, path: str, content: str | None = None) -> str:
        source = Path(workspace_files.__file__).read_text()
        script = (
            source
            + """
import json,sys
request=json.loads(sys.stdin.read())
root=Path('/workspace')
try:
    if request['action'] == 'read':
        value=read_file(root,request['path'])
    else:
        write_file(root,request['path'],request['content'])
        value='written'
    print(json.dumps({'value':value}))
except (ValueError,OSError,TypeError) as exc:
    print(json.dumps({'error':type(exc).__name__, 'message':str(exc)}))
"""
        )
        payload = json.dumps({"action": action, "path": path, "content": content})
        result = _checked(
            ["docker", "exec", "-i", self.keeper, "python", "-c", script], data=payload
        )
        response = json.loads(result.stdout)
        if "error" in response:
            raise ValueError(
                f"workspace file operation failed: {response['error']}: {response['message']}"
            )
        value: str = response["value"]
        return value

    def read_file(self, path: str) -> str:
        return self._file_op("read", path)

    def write_file(self, path: str, content: str) -> None:
        self._file_op("write", path, content)

    def snapshot(self, destination: Path) -> None:
        scan = """from pathlib import Path\nimport stat\nfor p in Path("/workspace").rglob("*"):\n    s=p.lstat()\n    if stat.S_ISLNK(s.st_mode) or not (stat.S_ISREG(s.st_mode) or stat.S_ISDIR(s.st_mode)):\n        raise SystemExit("workspace contains a symlink or special file")\n"""
        _checked(["docker", "exec", self.keeper, "python", "-c", scan], timeout=120)
        destination.mkdir(parents=True)
        _checked(
            ["docker", "cp", "-a", self.keeper + ":/workspace/.", str(destination.resolve())],
            timeout=120,
        )
        if any(p.is_symlink() for p in destination.rglob("*")):
            raise ValueError("snapshot contains a symbolic link")
        shutil.rmtree(self.workspace)
        shutil.copytree(destination, self.workspace, symlinks=True)

    def dispose(self) -> None:
        if self.record_path.exists():
            cleanup_record(self.record_path)
