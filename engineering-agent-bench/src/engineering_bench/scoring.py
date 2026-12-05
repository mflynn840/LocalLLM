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
    status: Literal["pass", "partial", "fail", "unverified", "blocked"]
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
        if self.status in ("unverified", "blocked") and self.awarded_points != 0:
            raise ValueError(f"{self.status} criterion must not receive points")
        return self


def score(criteria: list[Criterion]) -> dict[str, Any]:
    if not criteria:
        raise ValueError("at least one criterion is required")
    if len({criterion.id for criterion in criteria}) != len(criteria):
        raise ValueError("criterion IDs must be unique")
    total_weight = sum(criterion.weight for criterion in criteria)
    verified = [
        criterion for criterion in criteria if criterion.status in ("pass", "partial", "fail")
    ]
    verified_weight = sum(criterion.weight for criterion in verified)
    weighted = sum(
        criterion.weight * criterion.awarded_points / criterion.max_points
        for criterion in criteria
        if criterion.status in ("pass", "partial", "fail")
    )
    failed_gates = [
        criterion.id
        for criterion in criteria
        if criterion.gate and criterion.status in ("partial", "fail")
    ]
    unverified_gates = [
        criterion.id
        for criterion in criteria
        if criterion.gate and criterion.status in ("unverified", "blocked")
    ]
    return {
        "score": 100 * weighted / verified_weight if verified_weight else None,
        "verified_weight": verified_weight,
        "total_weight": total_weight,
        "verification_coverage": 100 * verified_weight / total_weight,
        "acceptance_passed": not failed_gates and not unverified_gates,
        "failed_gates": failed_gates,
        "unverified_gates": unverified_gates,
        "unverified_criteria": [c.id for c in criteria if c.status == "unverified"],
        "blocked_criteria": [c.id for c in criteria if c.status == "blocked"],
        "criteria": [c.model_dump() for c in criteria],
    }
