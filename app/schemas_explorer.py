from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas import EvaluationReport


SiteType = Literal[
    "directory",
    "marketplace",
    "product_catalog",
    "real_estate_listings",
    "job_board",
    "review_platform",
    "blog_article_site",
    "company_database",
    "mixed_listing_site",
    "document_repository",
    "app_like_site",
    "unknown",
]

PaginationType = Literal[
    "none",
    "query_param",
    "path_segment",
    "next_button",
    "javascript",
    "unknown",
]

ExtractionMode = Literal[
    "api_first",
    "json_embedded_first",
    "html_listing_then_detail",
    "html_table_extract",
    "document_parse_first",
    "browser_first",
    "manual_review_needed",
]

BlockerType = Literal[
    "probe_error",
    "login_required",
    "anti_bot_detected",
    "known_antibot_domain",
    "js_rendering_required",
    "access_limited",
    "unknown_structure",
]

ConfidenceLevel = Literal["low", "medium", "high"]


class SiteSignalSummary(BaseModel):
    is_html: bool
    is_probably_js_heavy: bool
    has_pagination_hint: bool
    has_login_hint: bool
    has_api_hint: bool
    has_table_hint: bool
    has_listing_hint: bool
    has_detail_page_hint: bool
    anti_bot_hint: bool
    item_link_count: int
    internal_link_count: int
    form_count: int
    script_count: int
    detected_signals: List[str] = Field(default_factory=list)


class SiteTargetExploration(BaseModel):
    url: str
    final_url: Optional[str] = None
    domain: str
    status_code: Optional[int] = None
    title: Optional[str] = None

    site_type: SiteType
    confidence: ConfidenceLevel

    listing_pages_detected: List[str] = Field(default_factory=list)
    detail_pages_detected: List[str] = Field(default_factory=list)
    pagination_type: PaginationType = "unknown"

    possible_api_endpoints: List[str] = Field(default_factory=list)
    possible_embedded_data_sources: List[str] = Field(default_factory=list)

    blockers: List[BlockerType] = Field(default_factory=list)
    recommended_extraction_mode: ExtractionMode

    extraction_path_notes: List[str] = Field(default_factory=list)
    signal_summary: SiteSignalSummary


class SiteExplorationResult(BaseModel):
    source_evaluation_summary: str
    preferred_strategy_from_agent_1: str
    detail_pages_required: bool

    targets_analysis: List[SiteTargetExploration]
    cross_target_risks: List[str] = Field(default_factory=list)

    exploration_summary: str
    recommended_global_strategy: str
    ready_for_agent_3: bool = True


class SiteExplorerInput(BaseModel):
    evaluation: EvaluationReport