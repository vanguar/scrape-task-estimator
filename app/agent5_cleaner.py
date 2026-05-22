from __future__ import annotations
from app.logging_utils import get_debug_sample_limit, log_debug_probe
from app.cleaner.cleaning_rules import clean_runner_result
from app.cleaner.dataset_evaluator import evaluate_cleaned_dataset
from app.export_contract import CleaningResult, ExportBundle
from app.runner_contract import RunnerResult


INFO_WARNING_PREFIXES = (
    "API runner starting with endpoint=",
    "API payload contained no records at ",
    "API pagination finished at ",
    "API mode extracted ",
    "Embedded JSON mode extracted ",
    "Embedded JSON diagnostics:",
    "Browser mode extracted ",
    "Stopped detail traversal after reaching max_detail_pages=",
    "Stopped extraction after reaching max_output_records=",
    "Stopped listing traversal after reaching max_listing_pages=",
    "Stopped listing traversal early: detail budget exhausted ",
    "Stopped API extraction after reaching max_output_records=",
)


class Agent5Cleaner:
    """
    Agent 5 converts raw runner output into an export-ready cleaned dataset.

    Current version:
    - trims and normalizes text
    - normalizes URLs
    - normalizes prices
    - removes empty rows
    - removes duplicates
    - applies dataset quality gate
    - returns JSON export bundle
    - distinguishes informational warnings from real partial-quality warnings
    """

    def _is_informational_warning(self, warning: str) -> bool:
        normalized = (warning or "").strip()
        return any(normalized.startswith(prefix) for prefix in INFO_WARNING_PREFIXES)

    def clean(self, runner_result: RunnerResult) -> CleaningResult:
        debug_limit = get_debug_sample_limit()

        log_debug_probe(
            "cleaner_raw_summary",
            raw_records_count=len(runner_result.raw_records),
        )
        for i, rec in enumerate(runner_result.raw_records[:debug_limit]):
            log_debug_probe(
                "cleaner_raw_record",
                idx=i,
                record=rec.data,
            )

        cleaned_records, quality_report = clean_runner_result(runner_result)

        desired_fields = list(runner_result.config.desired_fields or [])
        if not desired_fields:
            desired_fields = [field.field_name for field in runner_result.config.field_plans]

        semantic_task_brief = ""
        for note in runner_result.config.notes or []:
            note_text = str(note or "")
            if note_text.startswith("Semantic task brief: "):
                semantic_task_brief = note_text[len("Semantic task brief: "):].strip()
                break

        log_debug_probe(
            "cleaner_semantic_context",
            desired_fields=desired_fields[:debug_limit],
            semantic_task_brief=semantic_task_brief,
        )

        cleaned_records, quality_report = evaluate_cleaned_dataset(
            cleaned_records=cleaned_records,
            quality_report=quality_report,
            desired_fields=desired_fields,
            task_text=semantic_task_brief,
        )

        warnings = list(dict.fromkeys(
            list(runner_result.warnings) + list(quality_report.warnings)
        ))
        errors = list(dict.fromkeys(runner_result.errors))

        meaningful_warnings = []
        for warning in warnings:
            if self._is_informational_warning(warning):
                continue

            normalized = (warning or "").strip().lower()

            if normalized.startswith("detected ") and "weak long-text candidates" in normalized:
                continue

            meaningful_warnings.append(warning)

        if runner_result.status == "error":
            status = "error" if not cleaned_records else "partial"
        elif errors:
            status = "partial"
        elif meaningful_warnings:
            status = "partial"
        else:
            status = "ok"

        export_records = [item.data for item in cleaned_records]

        summary = (
            f"Cleaned dataset: input={quality_report.input_records}, "
            f"output={quality_report.output_records}, "
            f"duplicates_removed={quality_report.dropped_duplicate_records}, "
            f"empty_removed={quality_report.dropped_empty_records}, "
            f"low_completeness_rejected={quality_report.rejected_low_completeness_records}, "
            f"bad_description_rejected={quality_report.rejected_bad_description_records}, "
            f"avg_completeness={quality_report.average_record_completeness}."
        )

        return CleaningResult(
            status=status,
            runner_result=runner_result,
            cleaned_records=cleaned_records,
            quality_report=quality_report,
            export_bundle=ExportBundle(
                format="json",
                records=export_records,
            ),
            cleaner_summary=summary,
            warnings=warnings,
            errors=errors,
        )