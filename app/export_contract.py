from __future__ import annotations

from typing import Any, List, Literal

from pydantic import BaseModel, Field

from app.runner_contract import RunnerResult


CleanStatus = Literal["ok", "partial", "error"]


class CleanedRecord(BaseModel):
    data: dict[str, Any]
    source_url: str | None = None
    detail_url: str | None = None


class DatasetQualityReport(BaseModel):
    input_records: int = 0
    output_records: int = 0

    dropped_empty_records: int = 0
    dropped_duplicate_records: int = 0

    rejected_low_completeness_records: int = 0
    rejected_bad_description_records: int = 0
    weak_description_records: int = 0

    normalized_price_fields: int = 0
    normalized_url_fields: int = 0
    cleaned_text_fields: int = 0

    average_record_completeness: float = 0.0
    minimum_record_completeness_threshold: float = 0.0

    warnings: List[str] = Field(default_factory=list)


class ExportBundle(BaseModel):
    format: Literal["json", "csv", "excel"]
    records: List[dict[str, Any]] = Field(default_factory=list)


class CleaningResult(BaseModel):
    status: CleanStatus
    runner_result: RunnerResult
    cleaned_records: List[CleanedRecord] = Field(default_factory=list)
    quality_report: DatasetQualityReport
    export_bundle: ExportBundle
    cleaner_summary: str
    warnings: List[str] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)