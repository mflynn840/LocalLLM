"""Select built-in or trusted entry-point execution backends."""

from __future__ import annotations

from pathlib import Path

from .core import ProcessManager, Task
from .docker_volume import DockerVolumeManager
from .plugins import resolve


def create(task: Task, workspace: Path, logs: Path) -> ProcessManager:
    if task.execution_backend == "local":
        manager = ProcessManager(workspace, logs)
    elif task.execution_backend == "docker":
        manager = DockerVolumeManager(task, workspace, logs)
    else:
        plugin = resolve("engineering_bench.executors", task.execution_backend)
        manager = plugin.create(task, workspace, logs)
    manager.snapshot_excludes = list(task.snapshot_excludes)
    return manager
