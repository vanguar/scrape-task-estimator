from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


TrialStatus = Literal["ok", "partial", "error"]


class StrategyTrialMetrics(BaseModel):
    raw_records: int = 0
    cleaned_records: int = 0
    required_fields_coverage: float = 0.0
    overall_fields_coverage: float = 0.0
    empty_ratio: float = 0.0
    duplicate_ratio: float = 0.0
    errors_count: int = 0
    warnings_count: int = 0
    runtime_cost_score: float = 0.0
    quality_score: float = 0.0


class StrategyTrialResult(BaseModel):
    strategy_name: str
    runtime_mode: str
    status: TrialStatus
    metrics: StrategyTrialMetrics
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class StrategyDecision(BaseModel):
    chosen_strategy: str
    chosen_runtime_mode: str
    reason: str
    compared: list[StrategyTrialResult] = Field(default_factory=list)