from __future__ import annotations
import time
from app.agent3_scraper_builder import Agent3ScraperBuilder
from app.agent4_runner import Agent4Runner
from app.agent5_cleaner import Agent5Cleaner
from app.agents.site_explorer import Agent2SiteExplorer
from app.evaluator import evaluate_task
from app.export_contract import CleaningResult
from app.logging_utils import (
    log_pipeline_error,
    log_pipeline_event,
    log_stage_done,
    log_stage_start,
    new_pipeline_run_id,
)
from app.runner_contract import RunnerResult
from app.runtime_switcher import switch_runtime_if_needed
from app.schemas import EvaluateRequest
from app.schemas_builder import ScraperBuildResult
from app.schemas_explorer import SiteExplorationResult
from app.strategy_contract import StrategyDecision
from app.strategy_validator import StrategyValidator
from app.agent3_api_enricher import Agent3ApiEnricher

import asyncio
from app.config import settings

from app.selector_learning import remember_selector_learning_feedback

class StageTimeoutError(Exception):
    def __init__(self, stage: str, timeout_seconds: int, runtime_mode: str | None = None):
        self.stage = stage
        self.timeout_seconds = timeout_seconds
        self.runtime_mode = runtime_mode
        super().__init__(f"Stage '{stage}' timed out after {timeout_seconds}s.")


class PipelineTimeoutError(Exception):
    def __init__(self, timeout_seconds: int, pipeline_run_id: str):
        self.timeout_seconds = timeout_seconds
        self.pipeline_run_id = pipeline_run_id
        super().__init__(f"Pipeline timed out after {timeout_seconds}s.")

class Orchestrator:
    def __init__(self) -> None:
        self.agent2 = Agent2SiteExplorer()
        self.agent3_api_enricher = Agent3ApiEnricher()
        self.agent3 = Agent3ScraperBuilder()
        self.agent4 = Agent4Runner()
        self.agent5 = Agent5Cleaner()
        self.strategy_validator = StrategyValidator()

    def _resolve_api_enrich_timeout(self, request: EvaluateRequest) -> int:
        timeout_seconds = int(settings.stage_timeout_api_enrich)
        run_scope = str(getattr(request, "run_scope", "") or "").strip().lower()

        if run_scope == "quick":
            timeout_seconds = min(
                timeout_seconds,
                int(getattr(settings, "stage_timeout_api_enrich_quick", 12)),
            )

        return max(5, timeout_seconds)


    def _should_skip_api_enrich(self, build_result: ScraperBuildResult) -> bool:
        blockers = {str(b).lower() for b in (build_result.config.blockers or [])}
        return "known_antibot_domain" in blockers

    def _skip_api_enrich(
        self,
        *,
        pipeline_run_id: str,
        build_result: ScraperBuildResult,
    ) -> ScraperBuildResult:
        note = (
            "api_enrich skipped: domain is classified as known_antibot_domain. "
            "All API probes would be blocked; skipping to avoid timeout."
        )
        build_result.config.api_extraction_plan = None
        build_result.config.api_candidates = []
        build_result.config.notes.append(note)
        build_result.config.notes = list(dict.fromkeys(build_result.config.notes))
        log_pipeline_event(
            "api_enrich_skipped",
            pipeline_run_id,
            runtime_mode=build_result.config.runtime_mode,
            reason="known_antibot_domain",
        )
        return build_result

    def _can_continue_without_api_enrich(self, build_result: ScraperBuildResult) -> bool:
        config = build_result.config
        runtime_mode = str(config.runtime_mode or "").strip().lower()

        has_start_urls = bool(config.start_urls)
        has_field_plan = bool(config.field_plans)

        if not has_start_urls or not has_field_plan:
            return False

        # Если уже выбран явный API runtime с готовым plan, silently degrade нельзя.
        if runtime_mode == "api" and config.api_extraction_plan is not None:
            return False

        return True


    def _degrade_api_enrich(
        self,
        *,
        pipeline_run_id: str,
        build_result: ScraperBuildResult,
        exc: Exception,
        timeout_seconds: int | None = None,
    ) -> ScraperBuildResult:
        config = build_result.config

        if isinstance(exc, StageTimeoutError):
            reason = f"Stage 'api_enrich' timed out after {timeout_seconds}s."
        else:
            reason = f"{type(exc).__name__}: {exc}"

        warning = (
            "API enrichment degraded to no-api/no-enrich path: "
            f"{reason} Continuing with built runtime={config.runtime_mode}, "
            f"traversal={config.traversal_mode}, pagination={config.pagination_mode}."
        )

        config.api_extraction_plan = None
        config.api_candidates = []
        config.notes.append(warning)
        config.notes = list(dict.fromkeys(config.notes))

        build_result.warnings = list(dict.fromkeys([*build_result.warnings, warning]))

        log_pipeline_event(
            "api_enrich_degraded",
            pipeline_run_id,
            runtime_mode=config.runtime_mode,
            traversal_mode=config.traversal_mode,
            pagination_mode=config.pagination_mode,
            timeout_seconds=timeout_seconds,
            reason=reason,
        )

        return build_result    

    async def _run_stage_with_timeout(
        self,
        *,
        pipeline_run_id: str,
        stage: str,
        timeout_seconds: int,
        coro,
        runtime_mode: str | None = None,
    ):
        try:
            return await asyncio.wait_for(coro, timeout=timeout_seconds)
        except asyncio.TimeoutError:
            log_pipeline_event(
                "pipeline_stage_timeout",
                pipeline_run_id,
                stage=stage,
                timeout_seconds=timeout_seconds,
                runtime_mode=runtime_mode,
            )
            raise StageTimeoutError(
                stage=stage,
                timeout_seconds=timeout_seconds,
                runtime_mode=runtime_mode,
            )    

    async def run_until_builder(
        self,
        request: EvaluateRequest,
    ) -> tuple[dict, SiteExplorationResult, ScraperBuildResult]:
        evaluation = await evaluate_task(request)
        exploration = self.agent2.explore(evaluation)
        build_result = self.agent3.build(evaluation, exploration)

        return evaluation.model_dump(mode="json"), exploration, build_result

    async def run_until_runner(
        self,
        request: EvaluateRequest,
    ) -> tuple[dict, SiteExplorationResult, ScraperBuildResult, RunnerResult]:
        pipeline_run_id = new_pipeline_run_id()

        evaluation = await evaluate_task(request)
        exploration = self.agent2.explore(evaluation)
        build_result = self.agent3.build(evaluation, exploration)

        api_enrich_timeout = self._resolve_api_enrich_timeout(request)

        if self._should_skip_api_enrich(build_result):
            build_result = self._skip_api_enrich(
                pipeline_run_id=pipeline_run_id,
                build_result=build_result,
            )
        else:
            try:
                build_result = await self._run_stage_with_timeout(
                    pipeline_run_id=pipeline_run_id,
                    stage="api_enrich",
                    timeout_seconds=api_enrich_timeout,
                    coro=self.agent3_api_enricher.enrich(build_result),
                    runtime_mode=build_result.config.runtime_mode,
                )
            except Exception as exc:
                if self._can_continue_without_api_enrich(build_result):
                    build_result = self._degrade_api_enrich(
                        pipeline_run_id=pipeline_run_id,
                        build_result=build_result,
                        exc=exc,
                        timeout_seconds=api_enrich_timeout,
                    )
                else:
                    raise

        build_result, _strategy_decision = await self.strategy_validator.validate(build_result)
        runner_result = await self.agent4.run(build_result)

        return evaluation.model_dump(mode="json"), exploration, build_result, runner_result

    async def _run_pipeline_inner(
        self,
        request: EvaluateRequest,
        *,
        pipeline_run_id: str | None = None,
    ) -> tuple[
        dict,
        SiteExplorationResult,
        ScraperBuildResult,
        StrategyDecision,
        RunnerResult,
        CleaningResult,
        dict[str, float],
    ]:
        if not pipeline_run_id:
            pipeline_run_id = new_pipeline_run_id()

        stage_timings: dict[str, float] = {}

        evaluate_started = log_stage_start(
            pipeline_run_id,
            "evaluate",
            targets_count=len(request.targets),
            desired_fields_count=len(request.desired_fields),
        )
        try:
            evaluation = await self._run_stage_with_timeout(
                pipeline_run_id=pipeline_run_id,
                stage="evaluate",
                timeout_seconds=settings.stage_timeout_evaluate,
                coro=evaluate_task(request),
            )
            log_stage_done(
                pipeline_run_id,
                "evaluate",
                evaluate_started,
                task_type=evaluation.task_analysis.task_type,
                complexity_level=evaluation.complexity.level,
            )
            stage_timings["evaluate"] = round((time.perf_counter() - evaluate_started) * 1000, 2)
        except Exception as exc:
            log_pipeline_error(pipeline_run_id, "evaluate", f"{type(exc).__name__}: {repr(exc)}")
            raise

        explore_started = log_stage_start(pipeline_run_id, "explore")
        try:
            exploration = self.agent2.explore(evaluation)
            log_stage_done(
                pipeline_run_id,
                "explore",
                explore_started,
                targets_analyzed=len(exploration.targets_analysis),
                recommended_global_strategy=exploration.recommended_global_strategy,
            )
            stage_timings["explore"] = round((time.perf_counter() - explore_started) * 1000, 2)
        except Exception as exc:
            log_pipeline_error(pipeline_run_id, "explore", f"{type(exc).__name__}: {repr(exc)}")
            raise

        build_started = log_stage_start(pipeline_run_id, "build")
        try:
            build_result = self.agent3.build(evaluation, exploration)
            log_stage_done(
                pipeline_run_id,
                "build",
                build_started,
                runtime_mode=build_result.config.runtime_mode,
                traversal_mode=build_result.config.traversal_mode,
                pagination_mode=build_result.config.pagination_mode,
                warnings_count=len(build_result.warnings),
            )
            stage_timings["build"] = round((time.perf_counter() - build_started) * 1000, 2)
        except Exception as exc:
            log_pipeline_error(pipeline_run_id, "build", f"{type(exc).__name__}: {repr(exc)}")
            raise

        run_scope = str(getattr(request, "run_scope", "") or "").strip().lower()
        api_enrich_timeout = int(settings.stage_timeout_api_enrich)
        if run_scope == "quick":
            api_enrich_timeout = min(
                api_enrich_timeout,
                int(getattr(settings, "stage_timeout_api_enrich_quick", 12)),
            )
        api_enrich_timeout = max(5, api_enrich_timeout)

        if self._should_skip_api_enrich(build_result):
            build_result = self._skip_api_enrich(
                pipeline_run_id=pipeline_run_id,
                build_result=build_result,
            )
            stage_timings["api_enrich"] = 0.0
        else:
            enrich_started = log_stage_start(
                pipeline_run_id,
                "api_enrich",
                runtime_mode=build_result.config.runtime_mode,
            )
            try:
                build_result = await self._run_stage_with_timeout(
                    pipeline_run_id=pipeline_run_id,
                    stage="api_enrich",
                    timeout_seconds=api_enrich_timeout,
                    coro=self.agent3_api_enricher.enrich(build_result),
                    runtime_mode=build_result.config.runtime_mode,
                )
                log_stage_done(
                    pipeline_run_id,
                    "api_enrich",
                    enrich_started,
                    runtime_mode=build_result.config.runtime_mode,
                    api_candidates=len(build_result.config.api_candidates),
                    has_api_plan=build_result.config.api_extraction_plan is not None,
                )

                log_pipeline_event(
                    "api_enrich_debug",
                    pipeline_run_id,
                    api_candidates=len(build_result.config.api_candidates or []),
                    has_api_plan=build_result.config.api_extraction_plan is not None,
                    notes=[
                        note
                        for note in (build_result.config.notes or [])
                        if (
                            str(note).startswith("API candidate #")
                            or str(note).startswith("API discovery best candidate:")
                            or str(note).startswith("API discovery promoted")
                            or "js_bundle_probe_found=" in str(note)
                            or "best_from_js_bundle=" in str(note)
                            or "promoted_from_js_bundle=" in str(note)
                            or "records_key=" in str(note)
                            or "non_json_response" in str(note)
                            or "json_like_text_parse_failed" in str(note)
                            or "http_" in str(note)
                        )
                    ],
                )

                stage_timings["api_enrich"] = round((time.perf_counter() - enrich_started) * 1000, 2)
            except Exception as exc:
                log_pipeline_error(
                    pipeline_run_id,
                    "api_enrich",
                    f"{type(exc).__name__}: {repr(exc)}",
                    runtime_mode=build_result.config.runtime_mode,
                )

                if not self._can_continue_without_api_enrich(build_result):
                    raise

                build_result = self._degrade_api_enrich(
                    pipeline_run_id=pipeline_run_id,
                    build_result=build_result,
                    exc=exc,
                    timeout_seconds=api_enrich_timeout,
                )

                log_stage_done(
                    pipeline_run_id,
                    "api_enrich",
                    enrich_started,
                    runtime_mode=build_result.config.runtime_mode,
                    api_candidates=0,
                    has_api_plan=False,
                    degraded=True,
                    warnings_count=len(build_result.warnings),
                )
                stage_timings["api_enrich"] = round((time.perf_counter() - enrich_started) * 1000, 2)

        strategy_started = log_stage_start(
            pipeline_run_id,
            "strategy_validate",
            runtime_mode=build_result.config.runtime_mode,
        )
        try:
            build_result, strategy_decision = await self._run_stage_with_timeout(
                pipeline_run_id=pipeline_run_id,
                stage="strategy_validate",
                timeout_seconds=settings.stage_timeout_strategy_validate,
                coro=self.strategy_validator.validate(build_result),
                runtime_mode=build_result.config.runtime_mode,
            )
            log_stage_done(
                pipeline_run_id,
                "strategy_validate",
                strategy_started,
                chosen_strategy=strategy_decision.chosen_strategy,
                chosen_runtime_mode=strategy_decision.chosen_runtime_mode,
                compared_count=len(strategy_decision.compared),
            )
            stage_timings["strategy_validate"] = round((time.perf_counter() - strategy_started) * 1000, 2)
        except Exception as exc:
            log_pipeline_error(
                pipeline_run_id,
                "strategy_validate",
                f"{type(exc).__name__}: {repr(exc)}",
                runtime_mode=build_result.config.runtime_mode,
            )
            raise

        run_started = log_stage_start(
            pipeline_run_id,
            "run",
            runtime_mode=build_result.config.runtime_mode,
        )
        try:
            runner_result = await self._run_stage_with_timeout(
                pipeline_run_id=pipeline_run_id,
                stage="run",
                timeout_seconds=settings.stage_timeout_run,
                coro=self.agent4.run(build_result),
                runtime_mode=build_result.config.runtime_mode,
            )
            log_stage_done(
                pipeline_run_id,
                "run",
                run_started,
                runtime_mode=build_result.config.runtime_mode,
                runner_status=runner_result.status,
                pages_fetched=runner_result.stats.pages_fetched,
                listing_pages_processed=runner_result.stats.listing_pages_processed,
                detail_pages_processed=runner_result.stats.detail_pages_processed,
                records_extracted=runner_result.stats.records_extracted,
                warnings_count=len(runner_result.warnings),
                errors_count=len(runner_result.errors),
            )
            stage_timings["run"] = round((time.perf_counter() - run_started) * 1000, 2)
        except Exception as exc:
            log_pipeline_error(
                pipeline_run_id,
                "run",
                f"{type(exc).__name__}: {repr(exc)}",
                runtime_mode=build_result.config.runtime_mode,
            )
            raise

        clean_started = log_stage_start(
            pipeline_run_id,
            "clean",
            runtime_mode=build_result.config.runtime_mode,
        )
        try:
            cleaning_result = self.agent5.clean(runner_result)
            log_stage_done(
                pipeline_run_id,
                "clean",
                clean_started,
                cleaner_status=cleaning_result.status,
                output_records=cleaning_result.quality_report.output_records,
                rejected_low_completeness=cleaning_result.quality_report.rejected_low_completeness_records,
                rejected_bad_description=cleaning_result.quality_report.rejected_bad_description_records,
                warnings_count=len(cleaning_result.warnings),
                errors_count=len(cleaning_result.errors),
            )
            stage_timings["clean"] = round((time.perf_counter() - clean_started) * 1000, 2)
        except Exception as exc:
            log_pipeline_error(
                pipeline_run_id,
                "clean",
                f"{type(exc).__name__}: {repr(exc)}",
                runtime_mode=build_result.config.runtime_mode,
            )
            raise

        previous_config = build_result.config.model_copy(deep=True)
        previous_runner_hints = build_result.runner_hints.model_copy(deep=True)
        previous_runner_result = runner_result
        previous_cleaning_result = cleaning_result

        old_runtime = build_result.config.runtime_mode
        new_config, switched = switch_runtime_if_needed(
            build_result.config,
            runner_result,
            cleaning_result,
        )

        if switched:
            log_pipeline_event(
                "adaptive_runtime_switch",
                pipeline_run_id,
                old_runtime=old_runtime,
                new_runtime=new_config.runtime_mode,
            )
            build_result.config = new_config
            build_result.runner_hints.runtime_mode = new_config.runtime_mode
            build_result.runner_hints.use_browser = new_config.runtime_mode in ("browser", "hybrid")
            build_result.runner_hints.use_api_first = new_config.runtime_mode in ("api", "hybrid")
            build_result.runner_hints.use_embedded_json_first = bool(
                new_config.runtime_mode in ("http", "hybrid")
                and new_config.embedded_data_candidates
            )

            rerun_started = log_stage_start(
                pipeline_run_id,
                "adaptive_switch",
                old_runtime=old_runtime,
                new_runtime=build_result.config.runtime_mode,
            )
            try:
                runner_result = await self._run_stage_with_timeout(
                    pipeline_run_id=pipeline_run_id,
                    stage="adaptive_switch",
                    timeout_seconds=settings.stage_timeout_adaptive_switch,
                    coro=self.agent4.run(build_result),
                    runtime_mode=build_result.config.runtime_mode,
                )
                cleaning_result = self.agent5.clean(runner_result)
                log_stage_done(
                    pipeline_run_id,
                    "adaptive_switch",
                    rerun_started,
                    final_runtime_mode=build_result.config.runtime_mode,
                    runner_status=runner_result.status,
                    cleaner_status=cleaning_result.status,
                    output_records=cleaning_result.quality_report.output_records,
                    pages_fetched=runner_result.stats.pages_fetched,
                    records_extracted=runner_result.stats.records_extracted,
                )
                stage_timings["adaptive_switch"] = round((time.perf_counter() - rerun_started) * 1000, 2)
            except Exception as exc:
                log_pipeline_error(
                    pipeline_run_id,
                    "adaptive_switch",
                    f"{type(exc).__name__}: {repr(exc)}",
                    runtime_mode=build_result.config.runtime_mode,
                )
                attempted_runtime = build_result.config.runtime_mode
                rollback_note = (
                    f"Adaptive switch rollback: attempted {old_runtime} -> {attempted_runtime} "
                    f"failed with {type(exc).__name__}: {exc}. "
                    f"Restored previous runtime={old_runtime}."
                )
                build_result.config = previous_config
                build_result.runner_hints = previous_runner_hints
                runner_result = previous_runner_result
                cleaning_result = previous_cleaning_result
                build_result.config.notes.append(rollback_note)
                build_result.config.notes = list(dict.fromkeys(build_result.config.notes))
            else:
                switch_note = ""
                for note in reversed(build_result.config.notes):
                    if str(note).startswith("Adaptive runtime switch:"):
                        switch_note = str(note)
                        break

                pre_records = previous_runner_result.stats.records_extracted
                pre_output = previous_cleaning_result.quality_report.output_records
                pre_completeness = previous_cleaning_result.quality_report.average_record_completeness
                pre_errors = previous_runner_result.stats.errors_count

                post_records = runner_result.stats.records_extracted
                post_output = cleaning_result.quality_report.output_records
                post_completeness = cleaning_result.quality_report.average_record_completeness
                post_errors = runner_result.stats.errors_count

                delta_note = (
                    f"Adaptive switch delta: "
                    f"records_extracted {pre_records} -> {post_records}, "
                    f"output_records {pre_output} -> {post_output}, "
                    f"avg_completeness {pre_completeness} -> {post_completeness}, "
                    f"runtime_errors {pre_errors} -> {post_errors}."
                )
                build_result.config.notes.append(delta_note)
                build_result.config.notes = list(dict.fromkeys(build_result.config.notes))

                strategy_decision.chosen_strategy = f"{strategy_decision.chosen_strategy} -> adaptive_switch"
                strategy_decision.reason += (
                    f" Initial runtime={old_runtime}. "
                    f"Final runtime after adaptive switch: {build_result.config.runtime_mode}. "
                    f"{switch_note} {delta_note}"
                )

        def _extract_budget_value(text: str, marker: str) -> int:
            try:
                suffix = text.split(marker, 1)[1]
                token = (
                    suffix.split(".")[0]
                    .split(",")[0]
                    .split(")")[0]
                    .split(" ")[0]
                    .strip()
                )
                return int(token)
            except (ValueError, IndexError):
                return -1

        budget_hits: dict[str, int] = {}

        for warning in (runner_result.warnings or []):
            warning_str = str(warning)

            if "after reaching max_output_records=" in warning_str:
                budget_hits["max_output_records"] = _extract_budget_value(
                    warning_str,
                    "after reaching max_output_records=",
                )
                continue

            if "after reaching max_listing_pages=" in warning_str:
                budget_hits["max_listing_pages"] = _extract_budget_value(
                    warning_str,
                    "after reaching max_listing_pages=",
                )
                continue

            if "after reaching max_detail_pages=" in warning_str:
                budget_hits["max_detail_pages"] = _extract_budget_value(
                    warning_str,
                    "after reaching max_detail_pages=",
                )
                continue

            if "detail budget exhausted" in warning_str and "max_detail_pages=" in warning_str:
                budget_hits["max_detail_pages"] = _extract_budget_value(
                    warning_str,
                    "max_detail_pages=",
                )
                continue

        budget_summary_parts: list[str] = []
        for budget_name in ("max_listing_pages", "max_detail_pages", "max_output_records"):
            if budget_name in budget_hits:
                budget_summary_parts.append(f"{budget_name}=hit({budget_hits[budget_name]})")
            else:
                budget_summary_parts.append(f"{budget_name}=ok")

        budget_note = (
            f"Budget hits: {', '.join(budget_summary_parts)}. "
            f"final_runtime={build_result.config.runtime_mode}, "
            f"records_extracted={runner_result.stats.records_extracted}, "
            f"pages_fetched={runner_result.stats.pages_fetched}."
        )
        build_result.config.notes.append(budget_note)
        build_result.config.notes = list(dict.fromkeys(build_result.config.notes))

        try:
            remember_selector_learning_feedback(
                config=build_result.config,
                targets_analysis=exploration.targets_analysis,
                runner_result=runner_result,
                cleaning_result=cleaning_result,
            )
        except Exception as exc:
            log_pipeline_error(
                pipeline_run_id,
                "selector_learning_feedback",
                f"{type(exc).__name__}: {repr(exc)}",
                runtime_mode=build_result.config.runtime_mode,
            )

        return (
            evaluation.model_dump(mode="json"),
            exploration,
            build_result,
            strategy_decision,
            runner_result,
            cleaning_result,
            stage_timings,
        )
    async def run_full_pipeline(
        self,
        request: EvaluateRequest,
        *,
        pipeline_run_id: str | None = None,
    ):
        if not pipeline_run_id:
            pipeline_run_id = new_pipeline_run_id()

        try:
            return await asyncio.wait_for(
                self._run_pipeline_inner(request, pipeline_run_id=pipeline_run_id),
                timeout=settings.pipeline_timeout_seconds,
            )
        except asyncio.TimeoutError:
            log_pipeline_event(
                "pipeline_global_timeout",
                pipeline_run_id,
                timeout_seconds=settings.pipeline_timeout_seconds,
            )
            raise PipelineTimeoutError(
                timeout_seconds=settings.pipeline_timeout_seconds,
                pipeline_run_id=pipeline_run_id,
            )