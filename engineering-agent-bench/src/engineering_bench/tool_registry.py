"""Structured tool definitions and validation for the native agent."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from .core import ProcessManager, run_command
from .plugins import resolve


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class PathArgs(Args):
    path: str


class WriteArgs(PathArgs):
    content: str


class CommandArgs(Args):
    command: str
    cwd: str = "."


class ProcessArgs(Args):
    pid: int


class StatusArgs(ProcessArgs):
    offset: int = 0


BUILTINS: dict[str, tuple[str, type[Args]]] = {
    "read_file": ("Read a workspace file", PathArgs),
    "write_file": ("Write a workspace file", WriteArgs),
    "command": ("Run a shell command in the workspace", CommandArgs),
    "process_start": ("Start a background process", CommandArgs),
    "process_status": ("Read process status and incremental logs", StatusArgs),
    "process_stop": ("Stop a process group", ProcessArgs),
}


class ToolRegistry:
    def __init__(self, names: list[str] | None = None):
        self.names = names if names is not None else list(BUILTINS)
        self.plugins = {
            name: resolve("engineering_bench.tools", name)
            for name in self.names
            if name not in BUILTINS
        }

    def definitions(self) -> list[dict[str, Any]]:
        definitions = []
        for name in self.names:
            if name in BUILTINS:
                description, arguments = BUILTINS[name]
                schema = arguments.model_json_schema()
                schema.pop("title", None)
                definitions.append(
                    {
                        "type": "function",
                        "function": {
                            "name": name,
                            "description": description,
                            "parameters": schema,
                        },
                    }
                )
            else:
                definitions.append(self.plugins[name].definition)
        return definitions

    def execute(
        self,
        action: dict[str, Any],
        manager: ProcessManager,
        remaining: float,
        max_command_seconds: int,
        cancel: Path | None,
    ) -> str:
        name = action["name"]
        if name not in self.names:
            raise ValueError(f"tool not permitted: {name}")
        args = action["arguments"]
        if not isinstance(args, dict):
            raise TypeError("tool arguments must be an object")
        if name not in BUILTINS:
            value: str = self.plugins[name].execute(args, manager, remaining)
            return value
        parsed = BUILTINS[name][1].model_validate(args)
        if name == "read_file" and isinstance(parsed, PathArgs):
            return manager.read_file(parsed.path)
        if name == "write_file" and isinstance(parsed, WriteArgs):
            manager.write_file(parsed.path, parsed.content)
            return "written"
        if name == "command" and isinstance(parsed, CommandArgs):
            output = run_command(
                manager, parsed.command, parsed.cwd, min(remaining, max_command_seconds), cancel
            )
            if manager.infrastructure_failure(output["exit_code"]):
                raise RuntimeError(
                    "execution backend failed to launch command; inspect command log"
                )
            return json.dumps(output)
        if name == "process_start" and isinstance(parsed, CommandArgs):
            return json.dumps({"pid": manager.start(parsed.command, parsed.cwd)})
        if name == "process_status" and isinstance(parsed, StatusArgs):
            return json.dumps(manager.status(parsed.pid, parsed.offset))
        if name == "process_stop" and isinstance(parsed, ProcessArgs):
            manager.stop(parsed.pid)
            return "stopped"
        raise ValueError(f"invalid tool: {name}")
