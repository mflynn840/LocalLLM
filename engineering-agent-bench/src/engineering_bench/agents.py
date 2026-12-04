"""Agent configuration; external commands execute through the selected backend."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator


class Agent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    kind: Literal["native", "external"] = "native"
    command: str | None = None
    resume_command: str | None = None

    @model_validator(mode="after")
    def valid_command(self) -> Agent:
        if self.kind == "external" and not self.command:
            raise ValueError("external agent requires a command")
        if self.kind == "native" and (self.command or self.resume_command):
            raise ValueError("native agent must not specify commands")
        return self
