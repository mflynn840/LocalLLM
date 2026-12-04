"""Extension interfaces. Plugins execute as trusted harness code."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol

from .core import Model, ProcessManager, Task


class ModelBackend(Protocol):
    def __call__(
        self,
        model: Model,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        remaining: float | None,
        token_limit: int | None,
    ) -> dict[str, Any]: ...


class Evaluator(Protocol):
    def __call__(self, task: Task, submission: Path, directory: Path) -> dict[str, Any]: ...


class ResourceMonitor(Protocol):
    def __call__(self) -> list[dict[str, Any]]: ...


class ExecutionBackend(Protocol):
    def validate(self, task: Task) -> list[str]: ...
    def create(self, task: Task, workspace: Path, logs: Path) -> ProcessManager: ...


class ArtifactStore(Protocol):
    def collect(
        self, manager: ProcessManager, destination: Path, manifest: Path
    ) -> dict[str, str]: ...
    def verify(self, destination: Path, manifest: Path) -> bool: ...


class ReportGenerator(Protocol):
    def __call__(self, directory: Path, summary: dict[str, Any]) -> None: ...


class AgentBackend(Protocol):
    def __call__(self, task: Task, model: Model, manager: ProcessManager) -> dict[str, Any]: ...


class Tool(Protocol):
    def __call__(self, arguments: dict[str, Any], manager: ProcessManager) -> str: ...
