from __future__ import annotations

from app.schemas import EvaluationReport
from app.schemas_explorer import SiteExplorationResult
from app.explorer.exploration_planner import build_target_exploration


class Agent2SiteExplorer:
    """
    Agent 2 consumes EvaluationReport from Agent 1 and produces
    a structured exploration result for downstream scraper building.

    It does NOT repeat task analysis, pricing, or complexity scoring.
    It interprets probe outputs and builds a stable site exploration contract.
    """

    def explore(self, evaluation: EvaluationReport) -> SiteExplorationResult:
        targets_analysis = [
            build_target_exploration(evaluation=evaluation, probe=probe)
            for probe in evaluation.targets
        ]

        cross_target_risks: list[str] = []
        if len(targets_analysis) > 1:
            cross_target_risks.append(
                "Multiple targets may require per-domain extraction configs and separate schema normalization."
            )

        if any(item.blockers for item in targets_analysis):
            cross_target_risks.append(
                "At least one target has blockers that may require fallback strategy or manual review."
            )

        if any(item.recommended_extraction_mode == "browser_first" for item in targets_analysis):
            recommended_global_strategy = "hybrid_http_plus_browser"
        elif any(item.recommended_extraction_mode == "api_first" for item in targets_analysis):
            recommended_global_strategy = "api_first_then_html_fallback"
        elif all(item.recommended_extraction_mode == "document_parse_first" for item in targets_analysis):
            recommended_global_strategy = "document_parse_first"
        else:
            recommended_global_strategy = "html_first_then_detail_pages"

        summary_parts: list[str] = []
        for item in targets_analysis:
            summary_parts.append(
                (
                    f"{item.domain or item.url}: type={item.site_type}, "
                    f"mode={item.recommended_extraction_mode}, "
                    f"pagination={item.pagination_type}, "
                    f"blockers={','.join(item.blockers) if item.blockers else 'none'}"
                )
            )

        exploration_summary = " | ".join(summary_parts) if summary_parts else "No targets available for exploration."

        return SiteExplorationResult(
            source_evaluation_summary=evaluation.task_summary,
            preferred_strategy_from_agent_1=evaluation.execution_brief_for_agent_2.preferred_strategy,
            detail_pages_required=evaluation.execution_brief_for_agent_2.detail_pages_required,
            targets_analysis=targets_analysis,
            cross_target_risks=cross_target_risks,
            exploration_summary=exploration_summary,
            recommended_global_strategy=recommended_global_strategy,
            ready_for_agent_3=True,
        )