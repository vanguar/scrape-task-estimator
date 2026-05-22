from __future__ import annotations

from app.export_contract import CleaningResult
from app.runner_contract import RunnerResult
from app.strategy_contract import StrategyTrialMetrics


def _is_filled(value) -> bool:
    return value not in (None, "", [], {})


def _compute_field_coverage(
    records: list[dict],
    desired_fields: list[str],
    required_fields: set[str],
) -> tuple[float, float]:
    if not records or not desired_fields:
        return 0.0, 0.0

    total_cells = len(records) * len(desired_fields)
    filled_cells = 0

    required_total = len(records) * len(required_fields) if required_fields else 0
    required_filled = 0

    for record in records:
        for field in desired_fields:
            value = record.get(field)
            if _is_filled(value):
                filled_cells += 1
                if field in required_fields:
                    required_filled += 1

    overall = filled_cells / total_cells if total_cells else 0.0
    required = required_filled / required_total if required_total else overall
    return required, overall


def _runtime_cost(runtime_mode: str, strategy_name: str) -> float:
    if runtime_mode == "api":
        return 1.0
    if strategy_name == "embedded_json_trial":
        return 2.0
    if runtime_mode == "http":
        return 3.0
    if runtime_mode == "browser":
        return 6.0
    if runtime_mode == "hybrid":
        return 5.0
    return 4.0


def _compute_quality_penalties(
    *,
    raw_records: int,
    cleaned_records: int,
    cleaning_result: CleaningResult,
) -> tuple[float, float, float, float]:
    qr = cleaning_result.quality_report

    total_rejected = (
        qr.rejected_low_completeness_records
        + qr.rejected_bad_description_records
    )

    attempted_after_base_cleaning = cleaned_records + total_rejected
    rejected_ratio = (
        total_rejected / attempted_after_base_cleaning
        if attempted_after_base_cleaning > 0 else 0.0
    )

    completeness_penalty = 0.0
    avg_completeness = float(qr.average_record_completeness or 0.0)
    if avg_completeness > 0:
        if avg_completeness < 0.50:
            completeness_penalty = (0.50 - avg_completeness) * 60.0
        elif avg_completeness < 0.65:
            completeness_penalty = (0.65 - avg_completeness) * 20.0

    rejection_penalty = rejected_ratio * 35.0

    weak_text_penalty = 0.0
    if raw_records > 0 and qr.weak_description_records > 0:
        weak_ratio = qr.weak_description_records / raw_records
        if weak_ratio >= 0.20:
            weak_text_penalty = weak_ratio * 12.0

    zero_output_penalty = 25.0 if cleaned_records == 0 else 0.0

    return (
        round(completeness_penalty, 4),
        round(rejection_penalty, 4),
        round(weak_text_penalty, 4),
        round(zero_output_penalty, 4),
    )


def build_trial_metrics(
    *,
    strategy_name: str,
    runtime_mode: str,
    desired_fields: list[str],
    required_fields: set[str],
    runner_result: RunnerResult,
    cleaning_result: CleaningResult,
) -> StrategyTrialMetrics:
    raw_records = len(runner_result.raw_records)
    cleaned_records = cleaning_result.quality_report.output_records

    export_records = cleaning_result.export_bundle.records or []
    required_cov, overall_cov = _compute_field_coverage(
        records=export_records,
        desired_fields=desired_fields,
        required_fields=required_fields,
    )

    total_attempted = raw_records + cleaning_result.quality_report.dropped_empty_records

    empty_ratio = (
        cleaning_result.quality_report.dropped_empty_records / total_attempted
        if total_attempted else 1.0
    )
    duplicate_ratio = (
        cleaning_result.quality_report.dropped_duplicate_records / raw_records
        if raw_records else 0.0
    )

    errors_count = len(runner_result.errors) + len(cleaning_result.errors)
    warnings_count = len(runner_result.warnings) + len(cleaning_result.warnings)
    runtime_cost_score = _runtime_cost(runtime_mode, strategy_name)

    (
        completeness_penalty,
        rejection_penalty,
        weak_text_penalty,
        zero_output_penalty,
    ) = _compute_quality_penalties(
        raw_records=raw_records,
        cleaned_records=cleaned_records,
        cleaning_result=cleaning_result,
    )

    quality_score = (
        cleaned_records * 3.0
        + required_cov * 40.0
        + overall_cov * 20.0
        - empty_ratio * 25.0
        - duplicate_ratio * 15.0
        - errors_count * 8.0
        - warnings_count * 2.0
        - runtime_cost_score * 3.0
        - completeness_penalty
        - rejection_penalty
        - weak_text_penalty
        - zero_output_penalty
    )

    return StrategyTrialMetrics(
        raw_records=raw_records,
        cleaned_records=cleaned_records,
        required_fields_coverage=round(required_cov, 4),
        overall_fields_coverage=round(overall_cov, 4),
        empty_ratio=round(empty_ratio, 4),
        duplicate_ratio=round(duplicate_ratio, 4),
        errors_count=errors_count,
        warnings_count=warnings_count,
        runtime_cost_score=runtime_cost_score,
        quality_score=round(quality_score, 4),
    )


def pick_best_trial(compared):
    if not compared:
        raise RuntimeError("No strategy trials were produced by strategy validator.")

    all_zero_signal = all(
        item.metrics.cleaned_records == 0
        and item.metrics.required_fields_coverage == 0
        and item.metrics.overall_fields_coverage == 0
        for item in compared
    )

    if all_zero_signal:
        # Когда все стратегии дали полный ноль,
        # не надо выбирать "более дешёвую экзотику" вроде embedded_json_trial
        # только из-за runtime_cost_score.
        #
        # В таком тупиковом кейсе лучше предпочесть более базовый и
        # интерпретируемый маршрут для оператора:
        # html_trial > embedded_json_trial > api_trial > browser_trial.
        strategy_rank = {
            "html_trial": 4,
            "embedded_json_trial": 3,
            "api_trial": 2,
            "browser_trial": 1,
        }

        def zero_signal_sort_key(item):
            return (
                -item.metrics.errors_count,
                -item.metrics.warnings_count,
                strategy_rank.get(item.strategy_name, 0),
                -item.metrics.runtime_cost_score,
            )

        return max(compared, key=zero_signal_sort_key)

    def sort_key(item):
        return (
            item.metrics.quality_score,
            item.metrics.required_fields_coverage,
            item.metrics.overall_fields_coverage,
            item.metrics.cleaned_records,
            -item.metrics.runtime_cost_score,
        )

    return max(compared, key=sort_key)