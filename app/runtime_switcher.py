from __future__ import annotations

from urllib.parse import urlparse
from app.export_contract import CleaningResult
from app.runner_contract import RunnerResult
from app.schemas_builder import ScraperConfig


WEAK_API_ENDPOINT_PATHS = {
    "/api",
    "/api/",
    "/api/v1",
    "/api/v1/",
    "/graphql",
    "/api/graphql",
    "/wp-json",
    "/wp-json/",
}


def _is_js_heavy_target(config: ScraperConfig) -> bool:
    notes_blob = " ".join(config.notes or []).lower()
    blockers_blob = " ".join(config.blockers or []).lower()
    return (
        "js-heavy" in notes_blob
        or "js heavy" in notes_blob
        or "js_rendering_required" in blockers_blob
    )


def _has_strong_api_plan(config: ScraperConfig) -> bool:
    plan = config.api_extraction_plan
    if plan is None:
        return False

    endpoint = str(plan.endpoint_url or "").strip().lower()
    if not endpoint:
        return False

    if endpoint == "embedded_json":
        return False

    parsed = urlparse(endpoint)
    path = (parsed.path or "/").strip().lower()

    if path in WEAK_API_ENDPOINT_PATHS:
        return False

    if "wp-json" in path:
        return False

    return True

def _adaptive_browser_runtime_allowed() -> bool:
    # main.py sets WindowsProactorEventLoopPolicy on win32, so browser
    # runtime works correctly on all platforms.
    return True

def _choose_next_runtime(config: ScraperConfig) -> str | None:
    current = config.runtime_mode

    # После слабого http-результата:
    # - если есть сильный API plan -> api
    # - если target JS-heavy -> hybrid
    # - иначе -> browser
    #
    # ВАЖНО:
    # не уходим http -> api только потому, что api_extraction_plan вообще существует.
    # Иначе мусорный generic endpoint вроде /wp-json/ начинает ломать adaptive switch.
    if current == "http":
        if _has_strong_api_plan(config):
            return "api"
        if _is_js_heavy_target(config):
            return "hybrid"
        return "browser"

    # Если API не сработал — идём в hybrid, а не в browser напрямую.
    if current == "api":
        return "hybrid"

    # После hybrid уже можно добивать чистым browser.
    if current == "hybrid":
        return "browser"

    return None


def _has_poor_quality_signal(cleaning_result: CleaningResult) -> bool:
    qr = cleaning_result.quality_report

    if qr.output_records <= 0:
        return True

    if qr.average_record_completeness > 0 and qr.average_record_completeness < 0.50:
        return True

    total_rejected = (
        qr.rejected_low_completeness_records
        + qr.rejected_bad_description_records
    )

    attempted_after_base_cleaning = qr.output_records + total_rejected
    if attempted_after_base_cleaning > 0:
        rejected_ratio = total_rejected / attempted_after_base_cleaning
        if rejected_ratio >= 0.50:
            return True

    if qr.weak_description_records >= max(3, qr.output_records):
        return True

    return False


def _build_switch_reason(
    config: ScraperConfig,
    runner_result: RunnerResult,
    cleaning_result: CleaningResult,
) -> str | None:
    qr = cleaning_result.quality_report

    if runner_result.stats.records_extracted == 0:
        return "records_extracted=0"

    if qr.output_records == 0:
        return "output_records=0"

    if runner_result.stats.errors_count > 0:
        return f"runtime_errors={runner_result.stats.errors_count}"

    if qr.average_record_completeness > 0 and qr.average_record_completeness < 0.50:
        return f"low_average_completeness={qr.average_record_completeness}"

    total_rejected = (
        qr.rejected_low_completeness_records
        + qr.rejected_bad_description_records
    )
    attempted_after_base_cleaning = qr.output_records + total_rejected
    if attempted_after_base_cleaning > 0:
        rejected_ratio = total_rejected / attempted_after_base_cleaning
        if rejected_ratio >= 0.50:
            return (
                "quality_gate_rejected_too_much="
                f"{total_rejected}/{attempted_after_base_cleaning}"
            )

    if qr.weak_description_records >= max(3, qr.output_records):
        return f"weak_descriptions={qr.weak_description_records}"

    return None


def should_switch_runtime(
    config: ScraperConfig,
    runner_result: RunnerResult,
    cleaning_result: CleaningResult,
) -> bool:
    success_like = (
        runner_result.status == "ok"
        and cleaning_result.status in {"ok", "partial"}
        and cleaning_result.quality_report.output_records > 0
        and not _has_poor_quality_signal(cleaning_result)
    )
    if success_like:
        return False

    if runner_result.stats.records_extracted == 0:
        return True

    if cleaning_result.quality_report.output_records == 0:
        return True

    if runner_result.stats.errors_count > 0:
        return True

    if _has_poor_quality_signal(cleaning_result):
        return True

    return False


def switch_runtime_if_needed(
    config: ScraperConfig,
    runner_result: RunnerResult,
    cleaning_result: CleaningResult,
) -> tuple[ScraperConfig, bool]:
    if not should_switch_runtime(config, runner_result, cleaning_result):
        return config.model_copy(deep=True), False

    next_mode = _choose_next_runtime(config)
    if not next_mode or next_mode == config.runtime_mode:
        return config.model_copy(deep=True), False

    # Windows guard:
    # do not launch adaptive rerun into browser-capable modes
    # when the environment is known to fail on Playwright subprocess startup.
    if next_mode in {"browser", "hybrid"} and not _adaptive_browser_runtime_allowed():
        guarded_config = config.model_copy(deep=True)
        guarded_config.notes.append(
            f"Adaptive switch skipped: attempted {config.runtime_mode} -> {next_mode} "
            "was blocked on Windows because browser runtime is unstable in this environment."
        )
        guarded_config.notes = list(dict.fromkeys(guarded_config.notes))
        return guarded_config, False

    new_config = config.model_copy(deep=True)
    old_mode = new_config.runtime_mode
    reason = _build_switch_reason(config, runner_result, cleaning_result) or "unknown_reason"

    qr = cleaning_result.quality_report
    pre_switch_snapshot = (
        f"Adaptive switch pre-state: "
        f"records_extracted={runner_result.stats.records_extracted}, "
        f"output_records={qr.output_records}, "
        f"avg_completeness={qr.average_record_completeness}, "
        f"rejected_low_completeness={qr.rejected_low_completeness_records}, "
        f"rejected_bad_description={qr.rejected_bad_description_records}, "
        f"weak_descriptions={qr.weak_description_records}, "
        f"runtime_errors={runner_result.stats.errors_count}."
    )

    new_config.runtime_mode = next_mode
    new_config.notes.append(
        f"Adaptive runtime switch: {old_mode} -> {next_mode}. Reason: {reason}"
    )
    new_config.notes.append(pre_switch_snapshot)
    new_config.notes = list(dict.fromkeys(new_config.notes))

    return new_config, True