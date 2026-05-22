from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

import app.main as main_module
from app.export_contract import CleanedRecord, CleaningResult, DatasetQualityReport, ExportBundle
from app.pipeline_schemas import SelfHealingSummary
from app.runner_contract import RunnerExecutionStats, RunnerResult
from app.schemas_builder import RunnerHints, ScraperBuildResult, ScraperConfig
from app.schemas_explorer import SiteExplorationResult, SiteSignalSummary, SiteTargetExploration
from app.strategy_contract import StrategyDecision


@pytest.mark.asyncio
async def test_pipeline_run_non_timeout_failure_returns_html_sample_recovery_artifact(monkeypatch) -> None:
    main_module.init_db()

    config = ScraperConfig(
        target_domains=["example.com"],
        start_urls=["https://example.com"],
        runtime_mode="http",
        traversal_mode="listing_only",
        pagination_mode="none",
        desired_fields=["title", "url"],
        notes=[
            "API candidate #1: url=https://example.com/api/items?page=1, source=heuristic_guess, score=25.0",
            "Adaptive runtime switch: http -> browser. Reason: output_records=0",
            "Budget hits: max_listing_pages=ok, max_detail_pages=ok, max_output_records=ok. final_runtime=http, records_extracted=0, pages_fetched=0.",
        ],
    )
    hints = RunnerHints(runtime_mode="http")

    build_result = ScraperBuildResult(
        config=config,
        runner_hints=hints,
        build_confidence="low",
        builder_summary="test build summary",
        warnings=[],
    )

    strategy_decision = StrategyDecision(
        chosen_strategy="html_trial",
        chosen_runtime_mode="http",
        reason="test path",
        compared=[],
    )

    runner_result = RunnerResult(
        status="error",
        config=config,
        hints=hints,
        raw_records=[],
        stats=RunnerExecutionStats(errors_count=1),
        warnings=["No listing records extracted from https://example.com"],
        errors=["No records extracted"],
        visited_urls=["https://example.com"],
        debug_html_samples=[
            "reason=empty_extraction\nurl=https://example.com\n\n<html><body>no records</body></html>"
        ],
    )

    cleaning_result = CleaningResult(
        status="error",
        runner_result=runner_result,
        cleaned_records=[],
        quality_report=DatasetQualityReport(
            input_records=0,
            output_records=0,
            warnings=["Dataset quality gate rejected all cleaned records."],
        ),
        export_bundle=ExportBundle(format="json", records=[]),
        cleaner_summary="test cleaner summary",
        warnings=["Dataset quality gate rejected all cleaned records."],
        errors=["No usable records after cleaning"],
    )

    exploration = SiteExplorationResult(
        source_evaluation_summary="test evaluation",
        preferred_strategy_from_agent_1="http_parse_first",
        detail_pages_required=False,
        targets_analysis=[
            SiteTargetExploration(
                url="https://example.com",
                final_url="https://example.com",
                domain="example.com",
                status_code=200,
                title="Example",
                site_type="unknown",
                confidence="low",
                listing_pages_detected=[],
                detail_pages_detected=[],
                pagination_type="none",
                possible_api_endpoints=[],
                possible_embedded_data_sources=[],
                blockers=[],
                recommended_extraction_mode="manual_review_needed",
                extraction_path_notes=[],
                signal_summary=SiteSignalSummary(
                    is_html=True,
                    is_probably_js_heavy=False,
                    has_pagination_hint=False,
                    has_login_hint=False,
                    has_api_hint=False,
                    has_table_hint=False,
                    has_listing_hint=False,
                    has_detail_page_hint=False,
                    anti_bot_hint=False,
                    item_link_count=0,
                    internal_link_count=0,
                    form_count=0,
                    script_count=0,
                    detected_signals=["html_response"],
                ),
            )
        ],
        cross_target_risks=[],
        exploration_summary="example.com: type=unknown, mode=manual_review_needed, pagination=none, blockers=none",
        recommended_global_strategy="html_first_then_detail_pages",
        ready_for_agent_3=True,
    )

    async def fake_run_full_pipeline(self, request, *, pipeline_run_id=None):
        return (
            {"task_analysis": {"task_type": "generic_web_scraping"}},
            exploration,
            build_result,
            strategy_decision,
            runner_result,
            cleaning_result,
            {"run": 1.0},
        )

    monkeypatch.setattr(main_module.Orchestrator, "run_full_pipeline", fake_run_full_pipeline)
    monkeypatch.setattr(main_module, "get_current_run_failure_kind", lambda **kwargs: "empty_extraction")
    monkeypatch.setattr(main_module, "get_failure_signals", lambda **kwargs: ["debug_html_sample_present"])
    monkeypatch.setattr(main_module, "build_self_healing_summary", lambda **kwargs: {})
    monkeypatch.setattr(main_module, "remember_successful_domain_configs", lambda **kwargs: None)
    monkeypatch.setattr(main_module, "remember_successful_selectors", lambda **kwargs: None)
    monkeypatch.setattr(main_module, "remember_failed_domain_run", lambda **kwargs: None)
    monkeypatch.setattr(main_module, "save_pipeline_run", lambda **kwargs: 123)
    monkeypatch.setattr(
        main_module,
        "export_cleaning_result",
        lambda cleaning_result, output_format: ("json", "fake.json", "data/exports/fake.json"),
    )

    transport = ASGITransport(app=main_module.app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/pipeline/run",
            json={
                "task_text": "Extract title and url from this page.",
                "targets": ["https://example.com"],
                "desired_fields": ["title", "url"],
                "output_format": "json",
            },
        )

    assert response.status_code == 200, response.text
    data = response.json()

    assert data["status"] == "ok"
    assert data["runner_status"] == "error"
    assert data["cleaner_status"] == "error"
    assert data["recovery_artifacts"], data
    assert any(item.get("has_html_sample") is True for item in data["recovery_artifacts"]), data["recovery_artifacts"]

    assert data["diagnostics_notes"], data
    assert any(
        str(note).startswith("Adaptive runtime switch:")
        for note in data["diagnostics_notes"]
    ), data["diagnostics_notes"]
    assert any(
        str(note).startswith("Budget hits:")
        for note in data["diagnostics_notes"]
    ), data["diagnostics_notes"]
