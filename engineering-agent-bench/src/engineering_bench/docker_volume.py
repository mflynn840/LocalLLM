"""Disk-backed Docker workspaces with a logical size budget and keeper container."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from . import workspace_files, workspace_snapshot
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
    records = set(output.glob("*/.docker-resources.json"))
    # Earlier releases placed the run record inside logs; keep recovering those
    # interrupted runs while new records live directly under the run directory.
    records.update(output.glob("*/logs/.docker-resources.json"))
    for record in sorted(records):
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
            pids_limit=task.pids_limit,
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
        self.snapshot_excludes = list(task.snapshot_excludes)
        self.disk_budget_bytes = task.max_disk_bytes
        uid = uuid.uuid4().hex
        self.volume = "engbench-volume-" + uid
        self.keeper = "engbench-keeper-" + uid
        self.record_path = output.parent.parent / ".docker-resources.json"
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
            # Docker may reset the workspace root mode while copying an empty directory.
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

    def workspace_size_bytes(self) -> int:
        script = """import os,stat
total=0
for root, _, files in os.walk("/workspace", followlinks=False):
    for name in files:
        path=os.path.join(root,name)
        try:
            info=os.lstat(path)
        except FileNotFoundError:
            continue
        if stat.S_ISREG(info.st_mode):
            total += info.st_size
print(total)
"""
        result = _checked(["docker", "exec", self.keeper, "python", "-c", script], timeout=120)
        return int(result.stdout.strip())

    def check_workspace_budget(self, *, force: bool = False) -> bool:
        if self.disk_budget_bytes is None or self.disk_budget_exceeded:
            return self.disk_budget_exceeded
        now = time.monotonic()
        if not force and now - self._disk_usage_checked_at < 2.0:
            return False
        self.disk_usage_bytes = self.workspace_size_bytes()
        self._disk_usage_checked_at = now
        self.disk_budget_exceeded = self.disk_usage_bytes > self.disk_budget_bytes
        return self.disk_budget_exceeded

    def status(self, pid: int, offset: int = 0) -> dict[str, Any]:
        self.check_workspace_budget()
        return {
            **super().status(pid, offset),
            "workspace_disk_budget_exceeded": self.disk_budget_exceeded,
            "workspace_bytes": self.disk_usage_bytes,
        }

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
        self.check_workspace_budget(force=True)

    def snapshot(self, destination: Path) -> None:
        stage = "/workspace/.engbench-snapshot"
        _checked(
            [
                "docker",
                "exec",
                self.keeper,
                "python",
                "-c",
                "import shutil; shutil.rmtree('/workspace/.engbench-snapshot', ignore_errors=True)",
            ],
            timeout=30,
        )
        script = Path(workspace_snapshot.__file__).read_text() + (
            "\nimport json,sys\n"
            "payload=json.loads(sys.stdin.read())\n"
            "copy_filtered_workspace(Path('/workspace'), "
            "Path('/workspace/.engbench-snapshot'), payload['patterns'])\n"
        )
        _checked(
            ["docker", "exec", "-i", self.keeper, "python", "-c", script],
            data=json.dumps({"patterns": self.snapshot_excludes}),
            timeout=1800,
        )
        destination.mkdir(parents=True)
        try:
            _checked(
                [
                    "docker",
                    "cp",
                    "-a",
                    self.keeper + ":" + stage + "/.",
                    str(destination.resolve()),
                ],
                timeout=1800,
            )
        finally:
            subprocess.run(
                [
                    "docker",
                    "exec",
                    self.keeper,
                    "python",
                    "-c",
                    "import shutil; shutil.rmtree('/workspace/.engbench-snapshot', ignore_errors=True)",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=30,
                check=False,
            )
        if any(p.is_symlink() for p in destination.rglob("*")):
            raise ValueError("snapshot contains a symbolic link")
        if self.disk_budget_bytes is not None:
            snapshot_bytes = sum(
                path.stat().st_size
                for path in destination.rglob("*")
                if path.is_file() and not path.is_symlink()
            )
            if snapshot_bytes > self.disk_budget_bytes:
                shutil.rmtree(destination, ignore_errors=True)
                raise RuntimeError(
                    f"submission snapshot exceeds workspace disk budget "
                    f"({snapshot_bytes} > {self.disk_budget_bytes} bytes)"
                )
        shutil.rmtree(self.workspace)
        shutil.copytree(destination, self.workspace, symlinks=True)

    def dispose(self) -> None:
        if self.record_path.exists():
            cleanup_record(self.record_path)
