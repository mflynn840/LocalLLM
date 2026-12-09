"""Optional review of an agent's attempted final answer using public evidence only."""

from __future__ import annotations

import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, model_validator

from .context import estimate
from .core import ROOT, Model, validate_model
from .inference import InferenceCancelled, request
from .metrics import InferenceUsage
from .qwen_tokenizer import configured_counter
from .supervisor_config import SupervisorConfig


class SupervisorError(RuntimeError):
    pass


def _write_atomic(path: Path, content: str) -> None:
    temporary = path.with_name(f".{path.name}-{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(content)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["continue", "finish"]
    instruction: str = ""
    reason: str = ""

    @model_validator(mode="after")
    def require_instruction(self) -> Decision:
        if self.action == "continue" and not self.instruction.strip():
            raise ValueError("continue requires a nonempty instruction")
        return self


def review_model(config: SupervisorConfig) -> Model | None:
    if config.mode != "model":
        return None
    path = ROOT / "configs/models" / f"{config.review_model}.yaml"
    if not path.is_file():
        raise ValueError(f"unknown supervisor model: {config.review_model}")
    model = Model.model_validate(yaml.safe_load(path.read_text()))
    if model.backend == "fake":
        raise ValueError("supervisor review model must use a real model backend")
    errors = validate_model(model)
    if errors:
        raise ValueError("; ".join(errors))
    return model


def unchecked_items(checklist: str) -> list[str]:
    return [
        line.strip()
        for line in checklist.splitlines()
        if re.match(r"^\s*(?:[-*+]\s*)?\[\s\]", line)
    ]


def has_checkboxes(checklist: str) -> bool:
    return any(re.match(r"^\s*(?:[-*+]\s*)?\[[ xX]\]", line) for line in checklist.splitlines())


class Supervisor:
    def __init__(self, config: SupervisorConfig, model: Model | None = None):
        self.config = config
        self.model = model
        self.reprompts = 0
        self.reviews = 0
        self.input_tokens = 0
        self.input_bytes = 0
        self.generated_tokens = 0
        self.token_counts_complete = True
        self.usage_sources: set[str] = set()
        self.token_counter = configured_counter(model) if model is not None else None

    def review(
        self,
        prompt: str,
        final: str,
        checklist: str | None,
        trace: list[dict[str, Any]],
        directory: Path,
        remaining: float,
        cancel: Path,
    ) -> tuple[Decision, dict[str, Any]]:
        config = self.config
        self.reviews += 1
        if config.mode in ("checklist", "rules"):
            if checklist is None or not has_checkboxes(checklist):
                raise ValueError("public checklist is missing or contains no checkboxes")
            incomplete = unchecked_items(checklist)
            if not incomplete:
                return Decision(
                    action="finish", reason="No unchecked public checklist items remain."
                ), {"unchecked_count": 0}
            mode_name = "rule-based supervisor" if config.mode == "rules" else "checklist supervisor"
            prefix = f"Continue the task. The {mode_name} found unchecked public items:\n"
            suffix = f"\nSee {config.checklist_path} for the full list. Run appropriate checks and update items only when complete."
            content = "\n".join(incomplete)[
                : max(0, config.max_feedback_chars - len(prefix) - len(suffix))
            ]
            instruction = prefix + content + suffix
            return Decision(
                action="continue",
                instruction=instruction,
                reason="Unchecked public checklist items remain.",
            ), {"unchecked_count": len(incomplete)}
        if config.mode == "manual":
            folder = directory / "supervisor"
            folder.mkdir(mode=0o700, exist_ok=True)
            request_id = uuid.uuid4().hex
            target = folder / "request.json"
            _write_atomic(
                target,
                json.dumps(
                    {
                        "request_id": request_id,
                        "task_prompt": prompt[: config.max_feedback_chars],
                        "task_prompt_truncated": len(prompt) > config.max_feedback_chars,
                        "final_response": final[: config.max_feedback_chars],
                        "final_response_truncated": len(final) > config.max_feedback_chars,
                        "checklist": checklist[: config.max_feedback_chars] if checklist else None,
                        "checklist_truncated": bool(
                            checklist and len(checklist) > config.max_feedback_chars
                        ),
                        "recent_tools": [
                            {"name": item.get("name"), "success": item.get("success")}
                            for item in trace[-8:]
                        ],
                    },
                    indent=2,
                ),
            )
            deadline = time.monotonic() + min(remaining, config.manual_wait_seconds)
            response_path = folder / "response.json"
            try:
                while time.monotonic() < deadline:
                    if cancel.exists():
                        raise InferenceCancelled("supervision cancelled by user")
                    if response_path.exists():
                        response = json.loads(response_path.read_text())
                        response_path.unlink()
                        if response.get("request_id") == request_id:
                            return Decision.model_validate(response["decision"]), {
                                "request_id": request_id
                            }
                    time.sleep(0.1)
                raise TimeoutError("manual supervisor response timed out")
            finally:
                target.unlink(missing_ok=True)
                response_path.unlink(missing_ok=True)
        if config.mode == "model":
            if self.model is None:
                raise ValueError("supervisor model is not configured")
            if self.reviews > config.max_review_requests:
                raise ValueError("supervisor request budget exhausted")
            remaining_tokens = config.max_review_generated_tokens - self.generated_tokens
            if remaining_tokens <= 0:
                raise ValueError("supervisor generated-token budget exhausted")
            visible_trace = list(trace[-8:])
            system = "Review the agent's attempted final response against public task requirements. Return only JSON with action (continue or finish), instruction, and reason. If further work is needed, give a concrete instruction. Do not claim independent verification."
            while True:
                evidence = json.dumps(
                    {
                        "task_prompt": prompt,
                        "public_checklist": checklist,
                        "agent_final_response": final[: config.max_feedback_chars],
                        "final_response_truncated": len(final) > config.max_feedback_chars,
                        "recent_tools": visible_trace,
                    },
                    default=str,
                )
                messages: list[dict[str, Any]] = [
                    {"role": "system", "content": system},
                    {"role": "user", "content": evidence},
                ]
                input_size_bytes = estimate(messages)
                if self.token_counter is not None:
                    context_limit = (
                        self.model.context_window_tokens
                        - (self.model.output_reserve_tokens or self.model.max_tokens)
                        - self.model.prompt_safety_margin_tokens
                    )
                    context_size = self.token_counter.count(messages)
                else:
                    context_limit = (
                        self.model.context_window_bytes - self.model.output_reserve_bytes
                    )
                    context_size = input_size_bytes
                if (
                    context_size <= context_limit
                    and self.input_bytes + input_size_bytes <= config.max_review_input_bytes
                ):
                    break
                if not visible_trace:
                    raise ValueError(
                        "supervisor public requirements exceed context or input budget"
                    )
                visible_trace.pop(0)
            try:
                result = request(
                    self.model,
                    messages,
                    [],
                    min(remaining, config.review_timeout_seconds),
                    remaining_tokens,
                    cancel=cancel,
                )
            except Exception:
                self.token_counts_complete = False
                raise
            try:
                usage = InferenceUsage.model_validate(result.get("usage") or {})
                source = result.get(
                    "_bench_usage_source", "server" if self.model.backend == "openai" else None
                )
                if source not in ("server", "estimate"):
                    raise ValueError("supervisor backend must label usage as server or estimate")
                self.usage_sources.add(source)
            except Exception:
                self.token_counts_complete = False
                raise
            self.input_tokens += usage.prompt_tokens
            self.input_bytes += estimate(messages)
            self.generated_tokens += usage.completion_tokens
            attempts = result.get("_bench_attempts", [])
            if any(item.get("error") and item.get("tokens_consumed") is None for item in attempts):
                self.token_counts_complete = False
            if (
                self.input_bytes > config.max_review_input_bytes
                or self.generated_tokens > config.max_review_generated_tokens
            ):
                raise ValueError("supervisor token budget exceeded")
            if result["choices"][0].get("finish_reason") == "length":
                raise ValueError("supervisor response was truncated")
            content = (result["choices"][0]["message"].get("content") or "").strip()
            if content.startswith("```") and content.endswith("```"):
                content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()
            decision = Decision.model_validate(json.loads(content))
            if len(decision.instruction) > config.max_feedback_chars:
                raise ValueError("supervisor instruction exceeds maximum length")
            return decision, {
                "usage": usage.model_dump(),
                "usage_source": source,
                "attempts": attempts,
                "trace_items_provided": len(visible_trace),
                "final_response_truncated": len(final) > config.max_feedback_chars,
            }
        raise ValueError(f"unsupported supervisor mode: {config.mode}")


def submit_manual(
    directory: Path, instruction: str | None, finish: bool, max_chars: int = 16000
) -> None:
    if bool(instruction and instruction.strip()) == finish:
        raise ValueError("provide exactly one of an instruction or finish")
    if instruction and len(instruction) > max_chars:
        raise ValueError(f"instruction exceeds {max_chars} characters")
    request_path = directory / "supervisor/request.json"
    request_data = json.loads(request_path.read_text())
    decision = {
        "action": "finish" if finish else "continue",
        "instruction": instruction or "",
        "reason": "manual review",
    }
    target = request_path.with_name("response.json")
    _write_atomic(
        target,
        json.dumps({"request_id": request_data["request_id"], "decision": decision}),
    )
