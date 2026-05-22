from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.db import init_db, save_pipeline_run
from app.main import app


client = TestClient(app)


def _seed_pipeline_run(tmp_filename: str = "route_test_export.json") -> int:
    init_db()
    export_dir = Path("data") / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    (export_dir / tmp_filename).write_text('{"ok": true}', encoding="utf-8")

    return save_pipeline_run(
        request_data={
            "task_text": "Scrape demo products",
            "targets": ["https://example.com"],
            "desired_fields": ["title", "price", "url"],
            "output_format": "json",
        },
        task_type="ecommerce_scraping",
        exploration_summary="demo exploration",
        build_summary="demo build",
        runner_status="ok",
        cleaner_status="ok",
        quality_report={
            "input_records": 3,
            "output_records": 2,
            "dropped_empty_records": 0,
            "dropped_duplicate_records": 1,
            "rejected_low_completeness_records": 0,
            "rejected_bad_description_records": 0,
            "weak_description_records": 0,
            "normalized_price_fields": 2,
            "normalized_url_fields": 2,
            "cleaned_text_fields": 2,
            "average_record_completeness": 0.9,
            "minimum_record_completeness_threshold": 0.5,
            "warnings": [],
        },
        export_format="json",
        export_filename=tmp_filename,
        export_file_path=str(export_dir / tmp_filename),
        strategy_decision={
            "chosen_strategy": "html_trial",
            "chosen_runtime_mode": "http",
            "reason": "demo",
            "compared": [],
        },
        self_healing_summary={
            "enabled": True,
            "failure_memory_hits": 0,
            "recovery_actions": 0,
            "failure_memory_notes": [],
            "recovery_notes": [],
            "current_run_failure_kind": None,
            "current_run_recorded": False,
        },
        final_runtime_mode="http",
        output_records=2,
        pages_fetched=1,
        listing_pages_processed=1,
        detail_pages_processed=0,
        warnings_count=0,
        errors_count=0,
        adaptive_switch_used=False,
        diagnostics_notes=[
            "API discovery promoted runtime_mode=api with endpoint=https://example.com/api/items?page=1, records_path=items, pagination_mode=page_param.",
            "Budget hits: max_listing_pages=ok, max_detail_pages=ok, max_output_records=hit(500). final_runtime=api, records_extracted=500, pages_fetched=25.",
        ],
    )


def test_pipeline_history_list_route() -> None:
    _seed_pipeline_run("pipeline_history_list.json")
    response = client.get("/pipeline/history")
    assert response.status_code == 200

    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["items"]

    item = payload["items"][0]
    assert "final_runtime_mode" in item
    assert item["diagnostics_count"] == 2
    assert item["has_budget_hit"] is True
    assert item["has_api_promotion"] is True
    assert item["budget_hit_summary"] is not None
    assert "max_output_records=hit(500)" in item["budget_hit_summary"]


def test_pipeline_history_detail_route() -> None:
    run_id = _seed_pipeline_run("pipeline_history_detail.json")
    response = client.get(f"/pipeline/history/{run_id}")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["run_id"] == run_id
    assert payload["export"]["filename"] == "pipeline_history_detail.json"
    assert payload["final_runtime_mode"] == "http"
    assert payload["recovery_artifacts"] == []


def test_pipeline_history_detail_404() -> None:
    response = client.get("/pipeline/history/99999999")
    assert response.status_code == 404
