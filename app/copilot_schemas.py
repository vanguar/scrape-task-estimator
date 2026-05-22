from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


CopilotMode = Literal["post_run_analysis", "retry_advice"]
CopilotSeverity = Literal["info", "warning", "error"]
CopilotLang = Literal["en", "uk", "de"]


class CopilotFinding(BaseModel):
    title: str
    severity: CopilotSeverity = "info"
    explanation: str
    evidence: list[str] = Field(default_factory=list)


class CopilotSuggestedPayload(BaseModel):
    task_text: str = ""
    targets: list[str] = Field(default_factory=list)
    desired_fields: list[str] = Field(default_factory=list)
    output_format: str = "json"
    run_scope: str = "standard"
    retry_profile: Literal[
        "same_as_input",
        "safer_retry",
        "narrowed_fields_retry",
        "keep_api_bias",
        "scope_down_for_timeout",
        "split_strategy_hint_for_budget_cap",
    ] = "same_as_input"
    retry_hint: str = ""


class CopilotRequest(BaseModel):
    request: dict[str, Any] = Field(default_factory=dict)
    pipeline_result: dict[str, Any] = Field(default_factory=dict)
    history_context: list[dict[str, Any]] = Field(default_factory=list)
    user_question: str | None = None
    mode: CopilotMode = "post_run_analysis"
    lang: CopilotLang = "en"


class CopilotResponse(BaseModel):
    status: Literal["ok"] = "ok"
    summary: str
    top_findings: list[CopilotFinding] = Field(default_factory=list)
    recommended_action: str
    suggested_retry_payload: CopilotSuggestedPayload
    suggested_ui_focus: str = "result"
    operator_notes: list[str] = Field(default_factory=list)