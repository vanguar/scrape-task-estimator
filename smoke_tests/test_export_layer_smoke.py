from __future__ import annotations

from pathlib import Path

from app.export_contract import CleaningResult, DatasetQualityReport, ExportBundle
from app.exporters import _flatten_record, export_to_csv, export_to_xlsx
from app.runner_contract import RunnerExecutionStats, RunnerResult
from app.schemas_builder import FieldPlan, RunnerHints, ScraperConfig


def _build_min_runner_result() -> RunnerResult:
    config = ScraperConfig(
        runtime_mode="http",
        traversal_mode="listing_only",
        pagination_mode="none",
        desired_fields=["title", "price", "url", "description"],
        field_plans=[
            FieldPlan(field_name="title", extraction_hint="x"),
            FieldPlan(field_name="price", extraction_hint="x"),
            FieldPlan(field_name="url", extraction_hint="x"),
            FieldPlan(field_name="description", extraction_hint="x"),
        ],
    )
    hints = RunnerHints(runtime_mode="http")
    return RunnerResult(
        status="ok",
        config=config,
        hints=hints,
        raw_records=[],
        stats=RunnerExecutionStats(),
        warnings=[],
        errors=[],
        visited_urls=[],
    )


def _build_cleaning_result() -> CleaningResult:
    runner_result = _build_min_runner_result()
    return CleaningResult(
        status="ok",
        runner_result=runner_result,
        cleaned_records=[],
        quality_report=DatasetQualityReport(input_records=1, output_records=1),
        export_bundle=ExportBundle(
            format="json",
            records=[
                {
                    "title": "Example",
                    "price": {"raw": "$10", "currency": "$", "amount": 10.0},
                    "url": "https://example.com/item/1",
                    "description": "Long enough smoke-test description for export layer.",
                    "seller": {"name": "Alice", "rating": 4.8},
                }
            ],
        ),
        cleaner_summary="ok",
        warnings=[],
        errors=[],
    )


def test_flatten_record_splits_price_object_and_nested_dicts():
    flattened = _flatten_record(
        {
            "title": "Example",
            "price": {"raw": "$10", "currency": "$", "amount": 10.0},
            "seller": {"name": "Alice", "rating": 4.8},
        }
    )

    assert flattened["price_raw"] == "$10"
    assert flattened["price_currency"] == "$"
    assert flattened["price_amount"] == 10.0
    assert flattened["seller_name"] == "Alice"
    assert flattened["seller_rating"] == 4.8


def test_csv_and_xlsx_exports_smoke(tmp_path, monkeypatch):
    from app import exporters as exporters_module

    monkeypatch.setattr(exporters_module, "EXPORT_DIR", tmp_path)
    cleaning_result = _build_cleaning_result()

    csv_filename, csv_path = export_to_csv(cleaning_result)
    xlsx_filename, xlsx_path = export_to_xlsx(cleaning_result)

    assert csv_filename.endswith(".csv")
    assert xlsx_filename.endswith(".xlsx")
    assert Path(csv_path).exists()
    assert Path(xlsx_path).exists()

    csv_text = Path(csv_path).read_text(encoding="utf-8-sig")
    assert "price_raw" in csv_text
    assert "price_currency" in csv_text
    assert "price_amount" in csv_text
    assert "seller_name" in csv_text
