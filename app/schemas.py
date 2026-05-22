from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field, HttpUrl, field_validator

from app.task_config import TaskConfig


ComplexityLevel = Literal["easy", "medium", "hard", "expert"]
TaskType = Literal[
    "generic_web_scraping",
    "directory_extraction",
    "ecommerce_scraping",
    "lead_generation",
    "job_data_extraction",
    "database_export",
    "app_scraping",
    "document_extraction",
    "unknown",
]
BidRecommendation = Literal[
    "good_fit",
    "good_fit_with_questions",
    "caution",
    "avoid_fixed_price",
    "high_risk",
]

RunScope = Literal["quick", "standard", "full"]


class EvaluateRequest(BaseModel):
    task_text: str = Field(..., min_length=10)
    targets: List[HttpUrl] = Field(default_factory=list)
    desired_fields: List[str] = Field(default_factory=list)
    output_format: Optional[str] = "csv"
    run_scope: RunScope = "standard"
    task_config: Optional[TaskConfig] = None

    @field_validator("desired_fields", mode="before")
    @classmethod
    def normalize_desired_fields(cls, value):
        if value is None:
            return []

        if isinstance(value, str):
            raw_items = [item.strip() for item in value.split(",")]
        else:
            raw_items = list(value)

        normalized: list[str] = []

        for item in raw_items:
            field = str(item).strip()
            if not field:
                continue

            if len(field) >= 2 and field[0] == field[-1] and field[0] in {"'", '"'}:
                field = field[1:-1].strip()

            if field:
                normalized.append(field)

        return normalized


class TargetProbeResult(BaseModel):
    url: str
    final_url: Optional[str] = None
    status_code: Optional[int] = None
    content_type: Optional[str] = None
    title: Optional[str] = None

    is_html: bool = False
    is_probably_js_heavy: bool = False

    has_pagination_hint: bool = False
    has_login_hint: bool = False
    has_login_form_hint: bool = False
    has_api_hint: bool = False
    has_table_hint: bool = False
    has_listing_hint: bool = False
    has_detail_page_hint: bool = False
    anti_bot_hint: bool = False

    item_link_count: int = 0
    internal_link_count: int = 0
    form_count: int = 0
    script_count: int = 0

    detected_signals: List[str] = Field(default_factory=list)
    error: Optional[str] = None


class ComplexityReport(BaseModel):
    score: int
    level: ComplexityLevel
    reasoning: List[str]


class EffortEstimate(BaseModel):
    hours_min: int
    hours_max: int
    confidence: Literal["low", "medium", "high"]


class PriceEstimate(BaseModel):
    currency: str = "USD"
    fixed_price_min: int
    fixed_price_max: int
    hourly_equivalent_min: int
    hourly_equivalent_max: int
    basis: str


class RecommendedStack(BaseModel):
    primary: List[str]
    fallback: List[str]
    anti_bot: List[str]


class ExecutionBrief(BaseModel):
    preferred_strategy: str
    output_format: str
    validation_rules: List[str]
    detail_pages_required: bool


class TaskAnalysis(BaseModel):
    task_type: TaskType
    scope_signals: List[str]
    questions_for_client: List[str]
    bid_recommendation: BidRecommendation
    task_risks_from_brief: List[str]


class EvaluationReport(BaseModel):
    task_summary: str
    task_text: str | None = None
    task_analysis: TaskAnalysis
    targets: List[TargetProbeResult]
    complexity: ComplexityReport
    recommended_stack: RecommendedStack
    mechanics: List[str]
    effort_estimate: EffortEstimate
    price_estimate: PriceEstimate
    risks: List[str]
    execution_brief_for_agent_2: ExecutionBrief
    human_summary: str
    markdown_report: str
    desired_fields: list[str] = Field(default_factory=list)
    run_scope: RunScope = "standard"
    task_config: Optional[TaskConfig] = None


class EvaluateResponse(BaseModel):
    status: Literal["ok"]
    evaluation_id: int
    report: EvaluationReport


class HistoryItem(BaseModel):
    id: int
    created_at: str
    task_summary: str
    task_type: str
    complexity_level: str
    complexity_score: int
    bid_recommendation: str
    price_min: int
    price_max: int


class HistoryResponse(BaseModel):
    status: Literal["ok"]
    items: List[HistoryItem]


class HistoryDetailResponse(BaseModel):
    status: Literal["ok"]
    evaluation_id: int
    request: dict
    report: dict