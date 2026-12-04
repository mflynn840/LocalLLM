"""Validated weighted criteria and hard acceptance gates."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class Criterion(BaseModel):
    id: str
    description: str
    weight: float = Field(gt=0)
    max_points: float = Field(gt=0)
    awarded_points: float = Field(ge=0)
    status: Literal["pass", "partial", "fail"]
    gate: bool = False
    measurements: dict[str, Any] = Field(default_factory=dict)
    evidence: list[str] = Field(default_factory=list)
    failure: str | None = None

    @model_validator(mode="after")
    def valid_points(self) -> Criterion:
        if self.awarded_points > self.max_points:
            raise ValueError("awarded points exceed maximum")
        if self.status == "pass" and self.awarded_points != self.max_points:
            raise ValueError("passed criterion must receive full points")
        if self.status == "fail" and self.awarded_points != 0:
            raise ValueError("failed criterion must receive zero points")
        return self


def score(criteria: list[Criterion]) -> dict[str, Any]:
    if not criteria:
        raise ValueError("at least one criterion is required")
    if len({criterion.id for criterion in criteria}) != len(criteria):
        raise ValueError("criterion IDs must be unique")
    total_weight = sum(criterion.weight for criterion in criteria)
    weighted = sum(
        criterion.weight * criterion.awarded_points / criterion.max_points for criterion in criteria
    )
    gates = [
        criterion.id for criterion in criteria if criterion.gate and criterion.status != "pass"
    ]
    return {
        "score": 100 * weighted / total_weight,
        "acceptance_passed": not gates,
        "failed_gates": gates,
        "criteria": [c.model_dump() for c in criteria],
    }
