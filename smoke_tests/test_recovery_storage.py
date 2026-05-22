from __future__ import annotations

import pytest
import app.db as _db_module
from app.db import (
    fetch_recovery_artifacts_for_pipeline_run_id,
    fetch_recovery_artifacts_for_run_id,
    get_connection,
    save_recovery_artifact,
)


@pytest.fixture(autouse=True)
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(_db_module, "DB_PATH", tmp_path)
    monkeypatch.setattr(_db_module, "DB_FILE", tmp_path / "evaluations.db")
    _db_module.init_db()


def test_save_recovery_artifact_minimal():
    artifact_id = save_recovery_artifact(
        pipeline_run_id="test-run-001",
        domain="example.com",
        failure_kind="runner_error",
    )
    assert isinstance(artifact_id, int)
    assert artifact_id > 0


def test_save_recovery_artifact_full():
    artifact_id = save_recovery_artifact(
        pipeline_run_id="test-run-002",
        run_id=42,
        domain="books.toscrape.com",
        failure_kind="stage_timeout:run",
        runtime_mode="browser",
        traversal_mode="listing_then_detail",
        failing_html_sample="<html>test</html>",
        working_config_snapshot={
            "runtime_mode": "browser",
            "pagination_mode": "next_button",
        },
        signals=["Stage timed out after 60s", "records:0"],
        notes=["runtime=browser", "traversal=listing_then_detail"],
    )
    assert isinstance(artifact_id, int)

    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM recovery_artifacts WHERE id = ?",
        (artifact_id,),
    ).fetchone()
    conn.close()

    assert row["pipeline_run_id"] == "test-run-002"
    assert row["domain"] == "books.toscrape.com"
    assert row["failure_kind"] == "stage_timeout:run"
    assert row["runtime_mode"] == "browser"
    assert "browser" in row["working_config_snapshot"]
    assert "records:0" in row["signals_json"]
    assert "runtime=browser" in row["notes_json"]


def test_save_recovery_artifact_truncates_html_sample():
    artifact_id = save_recovery_artifact(
        pipeline_run_id="test-run-003",
        domain="example.com",
        failure_kind="empty_extraction",
        failing_html_sample="x" * 5000,
    )
    conn = get_connection()
    row = conn.execute(
        "SELECT failing_html_sample FROM recovery_artifacts WHERE id = ?",
        (artifact_id,),
    ).fetchone()
    conn.close()

    assert len(row["failing_html_sample"]) == 2000


def test_fetch_recovery_artifacts_for_run_id():
    save_recovery_artifact(
        pipeline_run_id="test-run-004",
        run_id=99,
        domain="quotes.toscrape.com",
        failure_kind="cleaner_zero_output",
        runtime_mode="browser",
        signals=["cleaned_records:0"],
    )
    save_recovery_artifact(
        pipeline_run_id="test-run-005",
        run_id=99,
        domain="quotes.toscrape.com",
        failure_kind="access_blocked",
        signals=["blocker:anti_bot_detected"],
    )
    save_recovery_artifact(
        pipeline_run_id="test-run-006",
        run_id=77,
        domain="other.com",
        failure_kind="empty_extraction",
    )

    results = fetch_recovery_artifacts_for_run_id(99)
    assert len(results) == 2
    assert all(r["domain"] == "quotes.toscrape.com" for r in results)
    assert results[0]["failure_kind"] == "access_blocked"

    results_other = fetch_recovery_artifacts_for_run_id(77)
    assert len(results_other) == 1

    results_none = fetch_recovery_artifacts_for_run_id(9999)
    assert results_none == []


def test_fetch_returns_signals_and_notes_as_lists():
    save_recovery_artifact(
        pipeline_run_id="test-run-007",
        run_id=55,
        domain="dummyjson.com",
        failure_kind="api_empty_records",
        signals=["api_pages:1", "records:0"],
        notes=["runtime=api"],
    )

    results = fetch_recovery_artifacts_for_run_id(55)
    assert len(results) == 1
    assert isinstance(results[0]["signals"], list)
    assert isinstance(results[0]["notes"], list)
    assert "records:0" in results[0]["signals"]
    assert "runtime=api" in results[0]["notes"]


def test_fetch_recovery_artifacts_for_pipeline_run_id():
    save_recovery_artifact(
        pipeline_run_id="pipe-001",
        run_id=10,
        domain="example.com",
        failure_kind="empty_extraction",
        signals=["records:0"],
        notes=["runtime=http"],
    )
    save_recovery_artifact(
        pipeline_run_id="pipe-001",
        domain="example.com",
        failure_kind="stage_timeout:run",
        signals=["Stage 'run' timed out after 60s."],
        notes=["abort_reason=Stage 'run' timed out after 60s."],
    )
    save_recovery_artifact(
        pipeline_run_id="pipe-002",
        run_id=11,
        domain="other.com",
        failure_kind="access_blocked",
    )

    results = fetch_recovery_artifacts_for_pipeline_run_id("pipe-001")
    assert len(results) == 2
    assert all(r["pipeline_run_id"] == "pipe-001" for r in results)
    assert results[0]["failure_kind"] == "stage_timeout:run"
    assert results[0]["run_id"] is None

    results_other = fetch_recovery_artifacts_for_pipeline_run_id("pipe-002")
    assert len(results_other) == 1
    assert results_other[0]["domain"] == "other.com"

    results_none = fetch_recovery_artifacts_for_pipeline_run_id("missing-pipeline-run-id")
    assert results_none == []    