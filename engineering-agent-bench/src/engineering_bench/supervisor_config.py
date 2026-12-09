"""Configuration for optional post-response supervision."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SupervisorConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["none", "checklist", "rules", "model", "manual"] = "none"
    max_reprompts: int = Field(default=2, ge=0, le=100)
    checklist_path: str | None = None
    review_model: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]+$")
    max_review_requests: int = Field(default=3, ge=1)
    max_review_input_bytes: int = Field(default=150000, ge=1)
    max_review_generated_tokens: int = Field(default=1500, ge=1)
    review_timeout_seconds: float = Field(default=60, gt=0)
    manual_wait_seconds: float = Field(default=300, gt=0)
    max_feedback_chars: int = Field(default=4000, ge=256, le=16000)
    share_tool_output: bool = False

    @model_validator(mode="after")
    def validate_mode(self) -> SupervisorConfig:
        if self.mode == "none" and self.checklist_path:
            raise ValueError("checklist_path requires an active supervisor")
        if self.share_tool_output and self.mode != "model":
            raise ValueError("share_tool_output applies only to model review")
        if self.mode in ("checklist", "rules") and not self.checklist_path:
            raise ValueError(f"{self.mode} mode requires checklist_path")
        if self.mode == "model" and not self.review_model:
            raise ValueError("model mode requires review_model")
        if self.mode != "model" and self.review_model:
            raise ValueError("review_model applies only to model mode")
        if self.checklist_path:
            path = PurePosixPath(self.checklist_path)
            if path.is_absolute() or ".." in path.parts or not path.parts:
                raise ValueError("checklist_path must be relative to the public workspace")
        return self
