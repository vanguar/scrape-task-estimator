from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import app.db as _db_module
import app.main as main_module
from app.main import app
from app.orchestrator import StageTimeoutError


client = TestClient(app)


@pytest.fixture(autouse=True)
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(_db_module, "DB_PATH", tmp_path)
    monkeypatch.setattr(_db_module, "DB_FILE", tmp_path / "evaluations.db")
    _db_module.init_db()


def test_pipeline_run_stage_timeout_returns_recovery_artifacts(monkeypatch):
    class FakeOrchestrator:
        async def run_full_pipeline(self, request, pipeline_run_id=None):
            raise StageTimeoutError(
                stage="run",
                timeout_seconds=60,
                runtime_mode="browser",
            )

    monkeypatch.setattr(main_module, "Orchestrator", FakeOrchestrator)

    response = client.post(
        "/pipeline/run",
        json={
            "task_text": "Scrape demo page",
            "targets": ["https://example.com/test"],
            "desired_fields": ["title", "price"],
            "output_format": "json",
        },
    )

    assert response.status_code == 200

    payload = response.json()
    assert payload["status"] == "error"
    assert payload["pipeline_run_id"]
    assert payload["timed_out_stage"] == "run"
    assert payload["abort_reason"] == "Stage 'run' timed out after 60s."
    assert len(payload["recovery_artifacts"]) == 1

    artifact = payload["recovery_artifacts"][0]
    assert artifact["pipeline_run_id"] == payload["pipeline_run_id"]
    assert artifact["domain"] == "example.com"
    assert artifact["failure_kind"] == "stage_timeout:run"
    assert artifact["runtime_mode"] == "browser"
    assert artifact["signals"] == ["Stage 'run' timed out after 60s."]
    assert "abort_reason=Stage 'run' timed out after 60s." in artifact["notes"]