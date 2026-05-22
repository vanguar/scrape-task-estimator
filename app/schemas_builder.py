from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


FieldSourceType = Literal[
    "listing_page",
    "detail_page",
    "api_response",
    "json_ld",
    "table",
    "unknown",
]

TraversalMode = Literal[
    "listing_only",
    "listing_then_detail",
    "single_page_table",
    "api_collection",
    "document_parse",
    "manual_review",
]

PaginationMode = Literal[
    "none",
    "query_param",
    "path_segment",
    "next_button",
    "javascript",
    "unknown",
]

RuntimeMode = Literal[
    "http",
    "browser",
    "api",
    "document",
    "hybrid",
]

BuildConfidence = Literal["low", "medium", "high"]

SelectorKind = Literal["css", "regex", "query_param", "path_pattern", "json_path", "heuristic"]
SelectorTarget = Literal["text", "attr", "html"]

ApiPaginationMode = Literal[
    "none",
    "page_param",
    "offset_limit",
    "unknown",
]


class SelectorCandidate(BaseModel):
    kind: SelectorKind = "css"
    value: str
    attr: Optional[str] = None
    target: SelectorTarget = "text"
    confidence: float = 0.5
    notes: Optional[str] = None


class FieldPlan(BaseModel):
    field_name: str
    source_type: FieldSourceType = "unknown"
    extraction_hint: str
    required: bool = False
    normalization_hint: Optional[str] = None


class FieldSelectorPlan(BaseModel):
    field_name: str
    source_type: FieldSourceType = "unknown"
    selectors: List[SelectorCandidate] = Field(default_factory=list)
    fallback_to_heuristics: bool = True


class ListingSelectorPlan(BaseModel):
    container_selectors: List[SelectorCandidate] = Field(default_factory=list)
    link_selectors: List[SelectorCandidate] = Field(default_factory=list)
    title_selectors: List[SelectorCandidate] = Field(default_factory=list)
    price_selectors: List[SelectorCandidate] = Field(default_factory=list)
    field_selector_plans: List[FieldSelectorPlan] = Field(default_factory=list)


class DetailSelectorPlan(BaseModel):
    field_selector_plans: List[FieldSelectorPlan] = Field(default_factory=list)


class PaginationSelectorPlan(BaseModel):
    mode: PaginationMode = "unknown"
    selectors: List[SelectorCandidate] = Field(default_factory=list)
    fallback_to_incremental_patterns: bool = True


class ListingTraversalPlan(BaseModel):
    start_urls: List[str] = Field(default_factory=list)
    listing_pages: List[str] = Field(default_factory=list)
    detail_pages_required: bool = False
    pagination_mode: PaginationMode = "unknown"
    traversal_mode: TraversalMode = "manual_review"


class ApiFieldMap(BaseModel):
    field_name: str
    source_key: str


class ApiExtractionPlan(BaseModel):
    endpoint_url: str
    records_path: Optional[str] = None
    pagination_mode: ApiPaginationMode = "none"
    page_param: Optional[str] = None
    limit_param: Optional[str] = None
    offset_param: Optional[str] = None
    page_start: int = 1
    page_size: Optional[int] = None
    field_maps: List[ApiFieldMap] = Field(default_factory=list)


class RunnerHints(BaseModel):
    runtime_mode: RuntimeMode
    use_browser: bool = False
    use_api_first: bool = False
    use_embedded_json_first: bool = False
    polite_delay_ms: int = 1200
    max_pages_soft_limit: int = 50
    store_raw_html: bool = True
    store_debug_samples: bool = False


class ScraperConfig(BaseModel):
    version: str = "1.2"
    target_domains: List[str] = Field(default_factory=list)
    start_urls: List[str] = Field(default_factory=list)

    runtime_mode: RuntimeMode
    traversal_mode: TraversalMode
    pagination_mode: PaginationMode

    listing_page_candidates: List[str] = Field(default_factory=list)
    detail_page_candidates: List[str] = Field(default_factory=list)
    api_candidates: List[str] = Field(default_factory=list)
    embedded_data_candidates: List[str] = Field(default_factory=list)

    desired_fields: List[str] = Field(default_factory=list)
    field_plans: List[FieldPlan] = Field(default_factory=list)

    listing_selector_plan: Optional[ListingSelectorPlan] = None
    detail_selector_plan: Optional[DetailSelectorPlan] = None
    pagination_selector_plan: Optional[PaginationSelectorPlan] = None
    api_extraction_plan: Optional[ApiExtractionPlan] = None

    validation_rules: List[str] = Field(default_factory=list)
    blockers: List[str] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)


class ScraperBuildResult(BaseModel):
    config: ScraperConfig
    runner_hints: RunnerHints
    build_confidence: BuildConfidence
    builder_summary: str
    warnings: List[str] = Field(default_factory=list)