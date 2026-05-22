from __future__ import annotations

from types import SimpleNamespace

import pytest

import app.orchestrator as orchestrator_module
from app.export_contract import CleaningResult, DatasetQualityReport, ExportBundle
from app.orchestrator import Orchestrator
from app.runner_contract import RunnerExecutionStats, RunnerResult
from app.schemas_builder import RunnerHints, ScraperBuildResult, ScraperConfig
from app.schemas_explorer import SiteExplorationResult, SiteSignalSummary, SiteTargetExploration
from app.strategy_contract import StrategyDecision

def _close_coro(coro) -> None:
    close = getattr(coro, "close", None)
    if callable(close):
        close()


class _FakeEvaluation:
    def __init__(self) -> None:
        self.task_analysis = SimpleNamespace(task_type="generic_web_scraping")
        self.complexity = SimpleNamespace(level="easy")

    def model_dump(self, mode: str = "json") -> dict:
        return {
            "task_analysis": {"task_type": "generic_web_scraping"},
            "complexity": {"level": "easy"},
        }


def _build_exploration() -> SiteExplorationResult:
    return SiteExplorationResult(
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


def _build_build_result(runtime_mode: str = "http") -> ScraperBuildResult:
    config = ScraperConfig(
        target_domains=["example.com"],
        start_urls=["https://example.com"],
        runtime_mode=runtime_mode,
        traversal_mode="listing_only",
        pagination_mode="none",
        desired_fields=["title", "url"],
        notes=["baseline-note"],
    )
    hints = RunnerHints(
        runtime_mode=runtime_mode,
        use_browser=runtime_mode in {"browser", "hybrid"},
        use_api_first=runtime_mode in {"api", "hybrid"},
        use_embedded_json_first=False,
        polite_delay_ms=1200,
        max_pages_soft_limit=5,
        store_raw_html=True,
        store_debug_samples=False,
    )
    return ScraperBuildResult(
        config=config,
        runner_hints=hints,
        build_confidence="low",
        builder_summary="test build summary",
        warnings=[],
    )


def _build_runner_result(
    config: ScraperConfig,
    hints: RunnerHints,
    *,
    status: str,
    records_extracted: int,
    pages_fetched: int,
    errors_count: int = 0,
) -> RunnerResult:
    return RunnerResult(
        status=status,
        config=config,
        hints=hints,
        raw_records=[],
        stats=RunnerExecutionStats(
            pages_fetched=pages_fetched,
            records_extracted=records_extracted,
            errors_count=errors_count,
        ),
        warnings=[],
        errors=[],
        visited_urls=["https://example.com"],
        debug_html_samples=[],
    )


def _build_cleaning_result(
    runner_result: RunnerResult,
    *,
    status: str,
    output_records: int,
) -> CleaningResult:
    return CleaningResult(
        status=status,
        runner_result=runner_result,
        cleaned_records=[],
        quality_report=DatasetQualityReport(
            input_records=max(runner_result.stats.records_extracted, 0),
            output_records=output_records,
        ),
        export_bundle=ExportBundle(format="json", records=[]),
        cleaner_summary="test cleaner summary",
        warnings=[],
        errors=[],
    )


@pytest.mark.asyncio
async def test_adaptive_runtime_switch_rolls_back_on_rerun_failure(monkeypatch) -> None:
    orchestrator = Orchestrator()

    fake_evaluation = _FakeEvaluation()
    exploration = _build_exploration()
    build_result = _build_build_result(runtime_mode="http")

    strategy_decision = StrategyDecision(
        chosen_strategy="html_trial",
        chosen_runtime_mode="http",
        reason="initial decision",
        compared=[],
    )

    initial_runner_result = _build_runner_result(
        build_result.config,
        build_result.runner_hints,
        status="partial",
        records_extracted=0,
        pages_fetched=1,
    )
    initial_cleaning_result = _build_cleaning_result(
        initial_runner_result,
        status="error",
        output_records=0,
    )

    switched_config = build_result.config.model_copy(deep=True)
    switched_config.runtime_mode = "browser"
    switched_config.notes.append(
        "Adaptive runtime switch: http -> browser. Reason: output_records=0"
    )

    monkeypatch.setattr(orchestrator.agent2, "explore", lambda evaluation: exploration)
    monkeypatch.setattr(orchestrator.agent3, "build", lambda evaluation, exploration: build_result)
    monkeypatch.setattr(
        orchestrator.agent5,
        "clean",
        lambda runner_result: initial_cleaning_result,
    )
    monkeypatch.setattr(
        orchestrator_module,
        "switch_runtime_if_needed",
        lambda config, runner_result, cleaning_result: (switched_config, True),
    )
    monkeypatch.setattr(
        orchestrator_module,
        "remember_selector_learning_feedback",
        lambda **kwargs: None,
    )

    async def fake_run_stage_with_timeout(
        *,
        pipeline_run_id: str,
        stage: str,
        timeout_seconds: int,
        coro,
        runtime_mode: str | None = None,
    ):
        _close_coro(coro)

        if stage == "evaluate":
            return fake_evaluation
        if stage == "api_enrich":
            return build_result
        if stage == "strategy_validate":
            return build_result, strategy_decision
        if stage == "run":
            return initial_runner_result
        if stage == "adaptive_switch":
            raise RuntimeError("forced adaptive rerun failure")
        raise AssertionError(f"Unexpected stage: {stage}")

    monkeypatch.setattr(orchestrator, "_run_stage_with_timeout", fake_run_stage_with_timeout)

    evaluation, _, final_build_result, final_strategy_decision, final_runner_result, final_cleaning_result, stage_timings = (
        await orchestrator._run_pipeline_inner(
            request=SimpleNamespace(targets=["https://example.com"], desired_fields=["title", "url"]),
            pipeline_run_id="test-roll-back",
        )
    )

    assert evaluation["task_analysis"]["task_type"] == "generic_web_scraping"

    # rollback happened
    assert final_build_result.config.runtime_mode == "http"
    assert final_build_result.runner_hints.runtime_mode == "http"
    assert final_build_result.runner_hints.use_browser is False
    assert final_build_result.runner_hints.use_api_first is False

    # previous results restored
    assert final_runner_result is initial_runner_result
    assert final_cleaning_result is initial_cleaning_result
    assert final_runner_result.stats.records_extracted == 0
    assert final_cleaning_result.quality_report.output_records == 0

    # no adaptive mutation of strategy trail on failed rerun
    assert final_strategy_decision.chosen_strategy == "html_trial"
    assert final_strategy_decision.reason == "initial decision"

    # but rollback diagnostics MUST be recorded in config notes
    assert any(
        str(note).startswith("Adaptive switch rollback:")
        for note in final_build_result.config.notes
    ), f"Expected rollback note in config.notes, got: {final_build_result.config.notes}"

    # adaptive_switch timing should not be recorded on failed rerun
    assert "adaptive_switch" not in stage_timings


@pytest.mark.asyncio
async def test_adaptive_runtime_switch_success_updates_strategy_reason(monkeypatch) -> None:
    orchestrator = Orchestrator()

    fake_evaluation = _FakeEvaluation()
    exploration = _build_exploration()
    build_result = _build_build_result(runtime_mode="http")

    strategy_decision = StrategyDecision(
        chosen_strategy="html_trial",
        chosen_runtime_mode="http",
        reason="initial decision",
        compared=[],
    )

    initial_runner_result = _build_runner_result(
        build_result.config,
        build_result.runner_hints,
        status="partial",
        records_extracted=0,
        pages_fetched=1,
    )
    initial_cleaning_result = _build_cleaning_result(
        initial_runner_result,
        status="error",
        output_records=0,
    )

    switched_config = build_result.config.model_copy(deep=True)
    switched_config.runtime_mode = "browser"
    switched_config.notes.append(
        "Adaptive runtime switch: http -> browser. Reason: output_records=0"
    )

    rerun_hints = build_result.runner_hints.model_copy(deep=True)
    rerun_hints.runtime_mode = "browser"
    rerun_hints.use_browser = True
    rerun_hints.use_api_first = False

    rerun_runner_result = _build_runner_result(
        switched_config,
        rerun_hints,
        status="ok",
        records_extracted=5,
        pages_fetched=2,
    )
    rerun_cleaning_result = _build_cleaning_result(
        rerun_runner_result,
        status="ok",
        output_records=5,
    )

    monkeypatch.setattr(orchestrator.agent2, "explore", lambda evaluation: exploration)
    monkeypatch.setattr(orchestrator.agent3, "build", lambda evaluation, exploration: build_result)

    clean_calls = {"count": 0}

    def fake_clean(runner_result):
        clean_calls["count"] += 1
        if clean_calls["count"] == 1:
            return initial_cleaning_result
        return rerun_cleaning_result

    monkeypatch.setattr(orchestrator.agent5, "clean", fake_clean)
    monkeypatch.setattr(
        orchestrator_module,
        "switch_runtime_if_needed",
        lambda config, runner_result, cleaning_result: (switched_config, True),
    )
    monkeypatch.setattr(
        orchestrator_module,
        "remember_selector_learning_feedback",
        lambda **kwargs: None,
    )

    async def fake_run_stage_with_timeout(
        *,
        pipeline_run_id: str,
        stage: str,
        timeout_seconds: int,
        coro,
        runtime_mode: str | None = None,
    ):
        _close_coro(coro)
        
        if stage == "evaluate":
            return fake_evaluation
        if stage == "api_enrich":
            return build_result
        if stage == "strategy_validate":
            return build_result, strategy_decision
        if stage == "run":
            return initial_runner_result
        if stage == "adaptive_switch":
            return rerun_runner_result
        raise AssertionError(f"Unexpected stage: {stage}")

    monkeypatch.setattr(orchestrator, "_run_stage_with_timeout", fake_run_stage_with_timeout)

    evaluation, _, final_build_result, final_strategy_decision, final_runner_result, final_cleaning_result, stage_timings = (
        await orchestrator._run_pipeline_inner(
            request=SimpleNamespace(targets=["https://example.com"], desired_fields=["title", "url"]),
            pipeline_run_id="test-switch-success",
        )
    )

    assert evaluation["task_analysis"]["task_type"] == "generic_web_scraping"

    assert final_build_result.config.runtime_mode == "browser"
    assert final_build_result.runner_hints.runtime_mode == "browser"
    assert final_build_result.runner_hints.use_browser is True

    assert final_runner_result is rerun_runner_result
    assert final_cleaning_result is rerun_cleaning_result
    assert final_runner_result.stats.records_extracted == 5
    assert final_cleaning_result.quality_report.output_records == 5

    assert final_strategy_decision.chosen_strategy == "html_trial -> adaptive_switch"
    assert "Initial runtime=http." in final_strategy_decision.reason
    assert "Final runtime after adaptive switch: browser." in final_strategy_decision.reason
    assert "Adaptive runtime switch: http -> browser. Reason: output_records=0" in final_strategy_decision.reason

    # delta diagnostics MUST be recorded both in config notes AND in strategy reason
    assert any(
        str(note).startswith("Adaptive switch delta:")
        for note in final_build_result.config.notes
    ), f"Expected delta note in config.notes, got: {final_build_result.config.notes}"
    assert "Adaptive switch delta:" in final_strategy_decision.reason
    assert "records_extracted 0 -> 5" in final_strategy_decision.reason
    assert "output_records 0 -> 5" in final_strategy_decision.reason

    assert "adaptive_switch" in stage_timings