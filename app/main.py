from __future__ import annotations

import sys
import asyncio
import time
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.api_utils import is_strong_api_plan
from app.config import settings
from app.db import (
    fetch_evaluation_by_id,
    fetch_history,
    fetch_pipeline_history,
    fetch_pipeline_run_by_id,
    fetch_recovery_artifacts_for_pipeline_run_id,
    fetch_recovery_artifacts_for_run_id,
    init_db,
    save_evaluation,
    save_pipeline_run,
    save_recovery_artifact,
)
from app.evaluator import evaluate_task
from app.exporters import export_cleaning_result
from app.export_contract import DatasetQualityReport
from app.knowledge_memory import remember_successful_domain_configs, count_memory_hits
from app.logging_utils import (
    log_pipeline_error,
    log_pipeline_event,
    log_stage_done,
    log_stage_start,
    new_pipeline_run_id,
)
from app.orchestrator import Orchestrator, StageTimeoutError, PipelineTimeoutError
from app.runner_contract import RunnerExecutionStats
from app.pipeline_schemas import (
    PipelineExportInfo,
    PipelineHistoryDetailResponse,
    PipelineHistoryItem,
    PipelineHistoryResponse,
    PipelineRunResponse,
    SelfHealingSummary,
)
from app.copilot_schemas import CopilotRequest, CopilotResponse
from app.operator_copilot import OperatorCopilot

from app.schemas import (
    EvaluateRequest,
    EvaluateResponse,
    HistoryDetailResponse,
    HistoryItem,
    HistoryResponse,
)
from app.self_healing import (
    build_self_healing_summary,
    get_current_run_failure_kind,
    get_failure_signals,
    remember_failed_domain_run,
    count_failure_memory_hits,
    count_recovery_actions,
)
from app.selector_memory import count_selector_memory_hits
from app.selector_learning import count_selector_learning_hits
from app.selector_memory import (
    init_selector_memory_table,
    remember_successful_selectors,
)
from app.selector_learning import init_selector_learning_table


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    init_selector_memory_table()
    init_selector_learning_table()

    from app.knowledge_memory import init_knowledge_memory_table
    from app.self_healing import init_failure_memory_table

    init_knowledge_memory_table()
    init_failure_memory_table()
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")
copilot = OperatorCopilot()

def _has_strong_api_plan(config) -> bool:
    return is_strong_api_plan(config.api_extraction_plan)


def _build_live_build_summary(build_result) -> str:
    config = build_result.config
    hints = build_result.runner_hints

    memory_hits = count_memory_hits(config)
    selector_memory_hits = count_selector_memory_hits(config)
    selector_learning_hits = count_selector_learning_hits(config)
    failure_memory_hits = count_failure_memory_hits(config)
    recovery_actions = count_recovery_actions(config)

    warnings_count = len(build_result.warnings or [])

    return (
        f"Built scraper config for {len(config.target_domains)} domain(s); "
        f"runtime={hints.runtime_mode}, "
        f"traversal={config.traversal_mode}, "
        f"pagination={config.pagination_mode}, "
        f"fields={len(config.field_plans)}, "
        f"api_candidates={len(config.api_candidates)}, "
        f"embedded_candidates={len(config.embedded_data_candidates)}, "
        f"memory_hits={memory_hits}, "
        f"selector_memory_hits={selector_memory_hits}, "
        f"selector_learning_hits={selector_learning_hits}, "
        f"failure_memory_hits={failure_memory_hits}, "
        f"recovery_actions={recovery_actions}, "
        f"warnings={warnings_count}."
    )


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "app": settings.app_name,
        "env": settings.app_env,
    }


@app.post("/evaluate", response_model=EvaluateResponse)
async def evaluate(request: EvaluateRequest):
    report = await evaluate_task(request)
    evaluation_id = save_evaluation(
        request.model_dump(mode="json"),
        report.model_dump(mode="json"),
    )
    return EvaluateResponse(status="ok", evaluation_id=evaluation_id, report=report)


@app.post("/pipeline/run", response_model=PipelineRunResponse)
async def pipeline_run(request: EvaluateRequest):
    pipeline_run_id = new_pipeline_run_id()
    log_pipeline_event(
        "pipeline_request_received",
        pipeline_run_id,
        targets_count=len(request.targets),
        desired_fields_count=len(request.desired_fields),
        output_format=request.output_format,
    )

    orchestrator = Orchestrator()

    try:
        evaluation, exploration, build_result, strategy_decision, runner_result, cleaning_result, stage_timings = (
            await orchestrator.run_full_pipeline(request, pipeline_run_id=pipeline_run_id)
        )
    except StageTimeoutError as exc:
        msg = str(exc)

        log_pipeline_error(
            pipeline_run_id,
            "pipeline_run",
            f"{type(exc).__name__}: {msg}",
            runtime_mode=exc.runtime_mode,
        )
        log_pipeline_event(
            "pipeline_run_aborted",
            pipeline_run_id,
            abort_reason="timeout",
            timed_out_stage=exc.stage,
        )

        _stage_timeout_artifacts = []

        try:
            _raw = str(request.targets[0]) if request.targets else "unknown"
            _domain = urlparse(_raw).netloc or _raw
            save_recovery_artifact(
                pipeline_run_id=pipeline_run_id,
                domain=_domain,
                failure_kind=f"stage_timeout:{exc.stage}",
                runtime_mode=exc.runtime_mode,
                signals=[msg],
                notes=[f"abort_reason={msg}"],
            )
        except Exception as recovery_exc:
            log_pipeline_error(
                pipeline_run_id,
                "recovery_artifact_save",
                f"{type(recovery_exc).__name__}: {repr(recovery_exc)}",
                runtime_mode=exc.runtime_mode,
            )

        try:
            _stage_timeout_artifacts = fetch_recovery_artifacts_for_pipeline_run_id(pipeline_run_id)
        except Exception as recovery_exc:
            log_pipeline_error(
                pipeline_run_id,
                "recovery_artifact_fetch",
                f"{type(recovery_exc).__name__}: {repr(recovery_exc)}",
                runtime_mode=exc.runtime_mode,
            )
            _stage_timeout_artifacts = []

        return PipelineRunResponse(
            status="error",
            pipeline_run_id=pipeline_run_id,
            task_type="unknown",
            exploration_summary="",
            build_summary="",
            runner_status="error",
            cleaner_status="error",
            stats=RunnerExecutionStats(),
            quality_report=DatasetQualityReport(),
            export=PipelineExportInfo(format="json", filename="", file_path=""),
            abort_reason=msg,
            timed_out_stage=exc.stage,
            errors=[msg],
            recovery_artifacts=_stage_timeout_artifacts,
        )
    except PipelineTimeoutError as exc:
        msg = str(exc)

        log_pipeline_error(
            pipeline_run_id,
            "pipeline_run",
            f"{type(exc).__name__}: {msg}",
        )
        log_pipeline_event(
            "pipeline_run_aborted",
            pipeline_run_id,
            abort_reason="global_pipeline_timeout",
            timed_out_stage=None,
        )

        _pipeline_timeout_artifacts = []

        try:
            _raw = str(request.targets[0]) if request.targets else "unknown"
            _domain = urlparse(_raw).netloc or _raw
            save_recovery_artifact(
                pipeline_run_id=pipeline_run_id,
                domain=_domain,
                failure_kind="global_pipeline_timeout",
                signals=[msg],
                notes=[f"abort_reason={msg}"],
            )
            _pipeline_timeout_artifacts = fetch_recovery_artifacts_for_pipeline_run_id(pipeline_run_id)
        except Exception:
            pass

        return PipelineRunResponse(
            status="error",
            pipeline_run_id=pipeline_run_id,
            task_type="unknown",
            exploration_summary="",
            build_summary="",
            runner_status="error",
            cleaner_status="error",
            stats=RunnerExecutionStats(),
            quality_report=DatasetQualityReport(),
            export=PipelineExportInfo(format="json", filename="", file_path=""),
            abort_reason=msg,
            timed_out_stage=None,
            errors=[msg],
            recovery_artifacts=_pipeline_timeout_artifacts,
        )
    except Exception as exc:
        log_pipeline_error(
            pipeline_run_id,
            "pipeline_run",
            f"{type(exc).__name__}: {repr(exc)}",
        )
        raise

    export_started = log_stage_start(
        pipeline_run_id,
        "export",
        requested_output_format=request.output_format or "json",
    )
    try:
        export_format, filename, file_path = export_cleaning_result(
            cleaning_result=cleaning_result,
            output_format=request.output_format or "json",
        )
        log_stage_done(
            pipeline_run_id,
            "export",
            export_started,
            export_format=export_format,
            export_filename=filename,
        )
        stage_timings["export"] = round((time.perf_counter() - export_started) * 1000, 2)
    except Exception as exc:
        log_pipeline_error(
            pipeline_run_id,
            "export",
            f"{type(exc).__name__}: {repr(exc)}",
            runtime_mode=build_result.config.runtime_mode,
        )
        raise

    warnings = list(
        dict.fromkeys(
            list(build_result.warnings)
            + list(runner_result.warnings)
            + list(cleaning_result.warnings)
        )
    )

    # Prepend known-hard-domain notes when the run produced zero records.
    if cleaning_result.quality_report.output_records == 0:
        hard_domain_notes = [
            note
            for target in (exploration.targets_analysis or [])
            if "known_antibot_domain" in (target.blockers or [])
            for note in (target.extraction_path_notes or [])
            if str(note).startswith("[KNOWN HARD DOMAIN]")
        ]
        for note in reversed(hard_domain_notes):
            if note not in warnings:
                warnings.insert(0, note)

    errors = list(
        dict.fromkeys(
            list(runner_result.errors)
            + list(cleaning_result.errors)
        )
    )

    api_enrich_notes = [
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
    ]

    diagnostics_notes = [
        note
        for note in (build_result.config.notes or [])
        if (
            str(note).startswith("API candidate #")
            or str(note).startswith("API discovery best candidate:")
            or str(note).startswith("API discovery promoted")
            or str(note).startswith("Adaptive runtime switch:")
            or str(note).startswith("Adaptive switch pre-state:")
            or str(note).startswith("Adaptive switch delta:")
            or str(note).startswith("Adaptive switch rollback:")
            or str(note).startswith("Adaptive switch skipped:")
            or str(note).startswith("Budget hits:")
            or "js_bundle_probe_found=" in str(note)
            or "best_from_js_bundle=" in str(note)
            or "promoted_from_js_bundle=" in str(note)
            or "records_key=" in str(note)
            or "non_json_response" in str(note)
            or "json_like_text_parse_failed" in str(note)
            or "http_" in str(note)
        )
    ]

    self_healing_summary = build_self_healing_summary(
        config=build_result.config,
        runner_result=runner_result,
        cleaning_result=cleaning_result,
    )

    final_runtime_mode = build_result.config.runtime_mode
    adaptive_switch_used = final_runtime_mode != strategy_decision.chosen_runtime_mode

    build_result.builder_summary = _build_live_build_summary(build_result)

    save_started = log_stage_start(
        pipeline_run_id,
        "save_pipeline_run",
        final_runtime_mode=final_runtime_mode,
    )
    try:
        run_id = save_pipeline_run(
            request_data=request.model_dump(mode="json"),
            task_type=evaluation["task_analysis"]["task_type"],
            exploration_summary=exploration.exploration_summary,
            build_summary=build_result.builder_summary,
            runner_status=runner_result.status,
            cleaner_status=cleaning_result.status,
            quality_report=cleaning_result.quality_report.model_dump(mode="json"),
            export_format=export_format,
            export_filename=filename,
            export_file_path=file_path,
            strategy_decision=strategy_decision.model_dump(mode="json"),
            self_healing_summary=self_healing_summary,
            final_runtime_mode=final_runtime_mode,
            output_records=cleaning_result.quality_report.output_records,
            pages_fetched=runner_result.stats.pages_fetched,
            listing_pages_processed=runner_result.stats.listing_pages_processed,
            detail_pages_processed=runner_result.stats.detail_pages_processed,
            warnings_count=len(warnings),
            errors_count=len(errors),
            adaptive_switch_used=adaptive_switch_used,
            stage_timings=stage_timings,
            diagnostics_notes=diagnostics_notes,
        )
        log_stage_done(
            pipeline_run_id,
            "save_pipeline_run",
            save_started,
            run_id=run_id,
            warnings_count=len(warnings),
            errors_count=len(errors),
        )
        stage_timings["save_pipeline_run"] = round((time.perf_counter() - save_started) * 1000, 2)
    except Exception as exc:
        log_pipeline_error(
            pipeline_run_id,
            "save_pipeline_run",
            f"{type(exc).__name__}: {repr(exc)}",
            runtime_mode=final_runtime_mode,
        )
        raise

    remember_successful_domain_configs(
        config=build_result.config,
        targets_analysis=exploration.targets_analysis,
        runner_status=runner_result.status,
        cleaner_status=cleaning_result.status,
        output_records=cleaning_result.quality_report.output_records,
    )

    remember_successful_selectors(
        config=build_result.config,
        targets_analysis=exploration.targets_analysis,
        runner_status=runner_result.status,
        cleaner_status=cleaning_result.status,
        output_records=cleaning_result.quality_report.output_records,
    )

    remember_failed_domain_run(
        config=build_result.config,
        targets_analysis=exploration.targets_analysis,
        runner_result=runner_result,
        cleaning_result=cleaning_result,
    )

    _recovery_failure_kind = get_current_run_failure_kind(
        config=build_result.config,
        runner_result=runner_result,
        cleaning_result=cleaning_result,
    )
    if _recovery_failure_kind is not None:
        try:
            _raw = str(request.targets[0]) if request.targets else "unknown"
            _domain = (
                (exploration.targets_analysis[0].domain or "").strip().lower()
                if exploration.targets_analysis
                else (urlparse(_raw).netloc or _raw)
            )
            save_recovery_artifact(
                pipeline_run_id=pipeline_run_id,
                run_id=run_id,
                domain=_domain,
                failure_kind=_recovery_failure_kind,
                runtime_mode=build_result.config.runtime_mode,
                traversal_mode=build_result.config.traversal_mode,
                working_config_snapshot=build_result.config.model_dump(mode="json"),
                signals=get_failure_signals(
                    config=build_result.config,
                    runner_result=runner_result,
                    cleaning_result=cleaning_result,
                ),
                notes=[str(note) for note in build_result.config.notes[:6]],
                failing_html_sample=(
                    runner_result.debug_html_samples[0]
                    if getattr(runner_result, "debug_html_samples", None)
                    else None
                ),
            )
        except Exception:
            pass

    log_pipeline_event(
        "pipeline_request_completed",
        pipeline_run_id,
        run_id=run_id,
        final_runtime_mode=final_runtime_mode,
        runner_status=runner_result.status,
        cleaner_status=cleaning_result.status,
        output_records=cleaning_result.quality_report.output_records,
    )

    _run_artifacts = []
    try:
        _run_artifacts = fetch_recovery_artifacts_for_pipeline_run_id(pipeline_run_id)
    except Exception:
        pass

    return PipelineRunResponse(
        status="ok",
        pipeline_run_id=pipeline_run_id,
        run_id=run_id,
        task_type=evaluation["task_analysis"]["task_type"],
        exploration_summary=exploration.exploration_summary,
        build_summary=build_result.builder_summary,
        runner_status=runner_result.status,
        cleaner_status=cleaning_result.status,
        stats=runner_result.stats,
        quality_report=cleaning_result.quality_report,
        export=PipelineExportInfo(
            format=export_format,
            filename=filename,
            file_path=file_path,
            preview_records=cleaning_result.export_bundle.records[:5],
        ),
        strategy_decision=strategy_decision,
        has_api_plan=_has_strong_api_plan(build_result.config),
        api_enrich_notes=api_enrich_notes,
        diagnostics_notes=diagnostics_notes,
        self_healing=SelfHealingSummary(**self_healing_summary),
        warnings=warnings,
        errors=errors,
        recovery_artifacts=_run_artifacts,
    )
@app.post("/pipeline/copilot", response_model=CopilotResponse)
async def pipeline_copilot(payload: CopilotRequest):
    response = copilot.analyze_post_run(
        request_data=payload.request,
        pipeline_result=payload.pipeline_result,
        lang=payload.lang,
        history_context=payload.history_context,
    )
    return response


@app.get("/download/{filename}")
async def download_file(filename: str):
    path = Path("data") / "exports" / filename

    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="File not found")

    return FileResponse(path=path, filename=filename)


@app.get("/history", response_model=HistoryResponse)
async def history(limit: int = 20):
    rows = fetch_history(limit=limit)
    items = [HistoryItem(**row) for row in rows]
    return HistoryResponse(status="ok", items=items)


@app.get("/history/{evaluation_id}", response_model=HistoryDetailResponse)
async def history_detail(evaluation_id: int):
    item = fetch_evaluation_by_id(evaluation_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Evaluation not found")

    return HistoryDetailResponse(
        status="ok",
        evaluation_id=item["id"],
        request=item["request"],
        report=item["report"],
    )


@app.get("/pipeline/history", response_model=PipelineHistoryResponse)
async def pipeline_history(limit: int = 20):
    rows = fetch_pipeline_history(limit=limit)
    items = [PipelineHistoryItem(**row) for row in rows]
    return PipelineHistoryResponse(status="ok", items=items)


@app.get("/pipeline/history/{run_id}", response_model=PipelineHistoryDetailResponse)
async def pipeline_history_detail(run_id: int):
    item = fetch_pipeline_run_by_id(run_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Pipeline run not found")

    return PipelineHistoryDetailResponse(
        status="ok",
        run_id=item["id"],
        created_at=item["created_at"],
        request=item["request"],
        task_type=item["task_type"],
        exploration_summary=item["exploration_summary"],
        build_summary=item["build_summary"],
        runner_status=item["runner_status"],
        cleaner_status=item["cleaner_status"],
        final_runtime_mode=item["final_runtime_mode"],
        quality_report=item["quality_report"],
        stats=item.get("stats", {
            "pages_fetched": int(item.get("pages_fetched", 0)),
            "listing_pages_processed": int(item.get("listing_pages_processed", 0)),
            "detail_pages_processed": int(item.get("detail_pages_processed", 0)),
            "records_extracted": int(item.get("output_records", 0)),
            "errors_count": int(item.get("errors_count", 0)),
            "selector_used_count": 0,
            "heuristic_used_count": 0,
            "json_ld_used_count": 0,
            "embedded_json_used_count": 0,
            "table_used_count": 0,
            "detail_fetch_success_count": 0,
            "detail_fetch_fail_count": 0,
            "pagination_next_count": 0,
            "api_used_count": 0,
            "api_pages_processed": 0,
            "api_records_mapped_count": 0,
        }),
        warnings_count=item["warnings_count"],
        errors_count=item["errors_count"],
        adaptive_switch_used=item["adaptive_switch_used"],
        stage_timings=item.get("stage_timings", {}),
        export=item.get("export", {
            "format": item.get("export_format"),
            "filename": item.get("export_filename"),
            "file_path": item.get("export_file_path"),
            "preview_records": [],
        }),
        strategy_decision=item["strategy_decision"],
        self_healing_summary=item["self_healing_summary"],
        diagnostics_notes=item.get("diagnostics_notes", []),
        recovery_artifacts=fetch_recovery_artifacts_for_run_id(run_id),
    )

@app.get("/pipeline-history-view", response_class=HTMLResponse)
async def ui_pipeline_history(request: Request):
    rows = fetch_pipeline_history(limit=50)
    return templates.TemplateResponse(
        "pipeline_history.html",
        {
            "request": request,
            "app_name": settings.app_name,
            "items": rows,
        },
    )


@app.get("/pipeline-history-view/{run_id}", response_class=HTMLResponse)
async def ui_pipeline_history_detail(request: Request, run_id: int):
    item = fetch_pipeline_run_by_id(run_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Pipeline run not found")

    return templates.TemplateResponse(
        "pipeline_detail.html",
        {
            "request": request,
            "app_name": settings.app_name,
            "run": item,
            "recovery_artifacts": fetch_recovery_artifacts_for_run_id(run_id),
        },
    )

@app.get("/", response_class=HTMLResponse)
async def ui_index(request: Request):
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "app_name": settings.app_name,
        },
    )


@app.get("/history-view", response_class=HTMLResponse)
async def ui_history(request: Request):
    rows = fetch_history(limit=50)
    return templates.TemplateResponse(
        "history.html",
        {
            "request": request,
            "app_name": settings.app_name,
            "items": rows,
        },
    )


@app.get("/history-view/{evaluation_id}", response_class=HTMLResponse)
async def ui_history_detail(request: Request, evaluation_id: int):
    item = fetch_evaluation_by_id(evaluation_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Evaluation not found")

    return templates.TemplateResponse(
        "detail.html",
        {
            "request": request,
            "app_name": settings.app_name,
            "evaluation_id": item["id"],
            "request_data": item["request"],
            "report": item["report"],
        },
    )


@app.exception_handler(Exception)
async def global_exception_handler(_, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={
            "status": "error",
            "message": str(exc),
        },
    )
