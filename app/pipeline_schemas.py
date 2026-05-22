from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.export_contract import DatasetQualityReport
from app.runner_contract import RunnerExecutionStats
from app.strategy_contract import StrategyDecision


class PipelineExportInfo(BaseModel):
    format: Literal["json", "csv", "excel"]
    filename: str
    file_path: str
    preview_records: list[dict[str, Any]] = Field(default_factory=list)


class SelfHealingSummary(BaseModel):
    enabled: bool = True
    failure_memory_hits: int = 0
    recovery_actions: int = 0
    failure_memory_notes: list[str] = Field(default_factory=list)
    recovery_notes: list[str] = Field(default_factory=list)
    current_run_failure_kind: str | None = None
    current_run_recorded: bool = False


class PipelineRunResponse(BaseModel):
    status: Literal["ok", "error"]
    pipeline_run_id: str
    run_id: int | None = None
    task_type: str
    exploration_summary: str
    build_summary: str
    runner_status: str
    cleaner_status: str
    stats: RunnerExecutionStats
    quality_report: DatasetQualityReport
    export: PipelineExportInfo
    strategy_decision: StrategyDecision | None = None
    has_api_plan: bool = False
    api_enrich_notes: list[str] = Field(default_factory=list)
    diagnostics_notes: list[str] = Field(default_factory=list)
    self_healing: SelfHealingSummary = Field(default_factory=SelfHealingSummary)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    recovery_artifacts: list[dict[str, Any]] = Field(default_factory=list)
    abort_reason: str | None = None
    timed_out_stage: str | None = None


class PipelineHistoryItem(BaseModel):
    id: int
    created_at: str
    task_type: str
    runner_status: str
    cleaner_status: str
    final_runtime_mode: str
    output_records: int
    pages_fetched: int
    listing_pages_processed: int
    detail_pages_processed: int
    warnings_count: int
    errors_count: int
    adaptive_switch_used: bool = False
    export_format: str
    export_filename: str
    diagnostics_count: int = 0
    has_budget_hit: bool = False
    has_api_promotion: bool = False
    budget_hit_summary: str | None = None


class PipelineHistoryResponse(BaseModel):
    status: Literal["ok"]
    items: list[PipelineHistoryItem] = Field(default_factory=list)


class PipelineHistoryDetailResponse(BaseModel):
    status: Literal["ok"]
    run_id: int
    created_at: str
    request: dict[str, Any]
    task_type: str
    exploration_summary: str
    build_summary: str
    runner_status: str
    cleaner_status: str
    final_runtime_mode: str
    quality_report: dict[str, Any]
    stats: dict[str, Any]
    warnings_count: int
    errors_count: int
    adaptive_switch_used: bool = False
    stage_timings: dict[str, float] = Field(default_factory=dict)
    export: dict[str, Any]
    strategy_decision: dict[str, Any] | None = None
    self_healing_summary: dict[str, Any] | None = None
    diagnostics_notes: list[str] = Field(default_factory=list)
    recovery_artifacts: list[dict[str, Any]] = Field(default_factory=list)
