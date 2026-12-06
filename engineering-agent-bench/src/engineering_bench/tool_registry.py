"""Structured tool definitions and validation for the native agent."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .core import ProcessManager, run_command
from .plugins import resolve

DEFAULT_COMMAND_TIMEOUT_SECONDS = 120


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class PathArgs(Args):
    path: str = Field(
        description=(
            "Workspace-relative path. Do not include a leading slash or `/workspace`; "
            "for example, use `src/game.ts`, not `/workspace/src/game.ts`."
        )
    )


class WriteArgs(PathArgs):
    content: str = Field(description="Complete text content to write to the workspace file.")


class StartArgs(Args):
    command: str = Field(
        description=(
            "Required, non-empty shell command to execute, for example `pwd` or `python -m pytest`. "
            "Put the executable command in this field. Commands run through `/bin/sh`; use POSIX "
            "syntax or invoke `bash -lc` for Bash-only features. When piping tests or builds, "
            "invoke `bash -o pipefail -lc` so failures propagate through `tee` and `tail`. "
            "Docker commands run in a fresh container; "
            "save persistent files under `/workspace` (the current task directory), not `/tmp` "
            "or host filesystem paths."
        )
    )
    cwd: str = Field(
        default=".", description="Workspace-relative working directory for the command."
    )


class CommandArgs(StartArgs):
    timeout: int | None = Field(
        default=None,
        gt=0,
        description=(
            "Optional synchronous command timeout in seconds. The harness caps this at the "
            "task's configured maximum. If omitted, the command gets 120 seconds or the lower "
            "task maximum; request a longer timeout explicitly for builds or setup work."
        ),
    )


class ProcessArgs(Args):
    pid: int = Field(description="Process ID returned by process_start.")


class StatusArgs(ProcessArgs):
    offset: int = Field(
        default=0, description="Byte offset for reading incremental process output."
    )


BUILTINS: dict[str, tuple[str, type[Args]]] = {
    "read_file": ("Read a workspace file", PathArgs),
    "write_file": ("Write a workspace file", WriteArgs),
    "command": (
        (
            "Run a synchronous shell command in a fresh isolated container. Calls share `/workspace` "
            "but have separate `/tmp`, processes, and localhost. To test a local service, start the "
            "server and client in the same command rather than separate `process_start` and "
            "`run_command` calls. Supply the required non-empty command string."
        ),
        CommandArgs,
    ),
    "process_start": (
        (
            "Start a shell command in a separate background container. Use `process_status` to read "
            "its logs; a separate `run_command` cannot reach its localhost. Supply the required command string."
        ),
        StartArgs,
    ),
    "process_status": ("Read process status and incremental logs for a process ID", StatusArgs),
    "process_stop": ("Stop a process group", ProcessArgs),
}

# Qwen-family models commonly collide the tool name `command` with its required
# `command` argument and emit an empty argument object. Keep the stable internal
# action name while exposing an unambiguous OpenAI function name.
PUBLIC_TOOL_NAMES = {"command": "run_command"}
INTERNAL_TOOL_NAMES = {public: internal for internal, public in PUBLIC_TOOL_NAMES.items()}


class ToolRegistry:
    def __init__(self, names: list[str] | None = None):
        selected = names if names is not None else list(BUILTINS)
        self.names = list(dict.fromkeys(self.canonical_name(name) for name in selected))
        self.plugins = {
            name: resolve("engineering_bench.tools", name)
            for name in self.names
            if name not in BUILTINS
        }

    @staticmethod
    def canonical_name(name: str) -> str:
        return INTERNAL_TOOL_NAMES.get(name, name)

    def is_permitted(self, name: str) -> bool:
        return self.canonical_name(name) in self.names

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
                            "name": PUBLIC_TOOL_NAMES.get(name, name),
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
        name = self.canonical_name(action["name"])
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
                manager,
                parsed.command,
                parsed.cwd,
                min(
                    remaining,
                    max_command_seconds,
                    parsed.timeout
                    if parsed.timeout is not None
                    else min(max_command_seconds, DEFAULT_COMMAND_TIMEOUT_SECONDS),
                ),
                cancel,
            )
            if manager.infrastructure_failure(output["exit_code"]):
                raise RuntimeError(
                    "execution backend failed to launch command; inspect command log"
                )
            return json.dumps(output)
        if name == "process_start" and isinstance(parsed, StartArgs):
            return json.dumps({"pid": manager.start(parsed.command, parsed.cwd)})
        if name == "process_status" and isinstance(parsed, StatusArgs):
            return json.dumps(manager.status(parsed.pid, parsed.offset))
        if name == "process_stop" and isinstance(parsed, ProcessArgs):
            manager.stop(parsed.pid)
            return "stopped"
        raise ValueError(f"invalid tool: {name}")
