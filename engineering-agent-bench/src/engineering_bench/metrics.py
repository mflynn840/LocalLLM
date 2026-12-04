"""Normalized inference usage and metric availability."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class PromptDetails(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)
    cached_tokens: int | None = Field(default=None, ge=0)


class CompletionDetails(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)
    reasoning_tokens: int | None = Field(default=None, ge=0)


class InferenceUsage(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    prompt_tokens_details: PromptDetails | None = None
    completion_tokens_details: CompletionDetails | None = None
