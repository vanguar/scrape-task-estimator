from __future__ import annotations

from typing import Any, List, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas_builder import RunnerHints, ScraperConfig


RunnerStatus = Literal["ok", "partial", "error"]


class RawRecord(BaseModel):
    data: dict[str, Any]
    source_url: Optional[str] = None
    detail_url: Optional[str] = None


class RunnerExecutionStats(BaseModel):
    pages_fetched: int = 0
    listing_pages_processed: int = 0
    detail_pages_processed: int = 0
    records_extracted: int = 0
    errors_count: int = 0

    selector_used_count: int = 0
    heuristic_used_count: int = 0
    json_ld_used_count: int = 0
    embedded_json_used_count: int = 0
    table_used_count: int = 0

    detail_fetch_success_count: int = 0
    detail_fetch_fail_count: int = 0

    pagination_next_count: int = 0

    api_used_count: int = 0
    api_pages_processed: int = 0
    api_records_mapped_count: int = 0


class RunnerResult(BaseModel):
    status: RunnerStatus
    config: ScraperConfig
    hints: RunnerHints
    raw_records: List[RawRecord] = Field(default_factory=list)
    stats: RunnerExecutionStats
    warnings: List[str] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)
    visited_urls: List[str] = Field(default_factory=list)
    debug_html_samples: List[str] = Field(default_factory=list)