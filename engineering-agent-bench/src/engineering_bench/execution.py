"""Select built-in or trusted entry-point execution backends."""

from __future__ import annotations

from pathlib import Path

from .core import ProcessManager, Task
from .docker_volume import DockerVolumeManager
from .plugins import resolve


def create(task: Task, workspace: Path, logs: Path) -> ProcessManager:
    if task.execution_backend == "local":
        return ProcessManager(workspace, logs)
    if task.execution_backend == "docker":
        return DockerVolumeManager(task, workspace, logs)
    plugin = resolve("engineering_bench.executors", task.execution_backend)
    return plugin.create(task, workspace, logs)
