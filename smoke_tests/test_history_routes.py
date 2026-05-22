from __future__ import annotations

import importlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def main_module(monkeypatch):
    module = importlib.import_module("app.main")
    return module


@pytest.fixture()
def client(main_module):
    with TestClient(main_module.app) as test_client:
        yield test_client


def test_history_returns_items(client, main_module, monkeypatch):
    sample_rows = [
        {
            "id": 11,
            "created_at": "2026-03-18 18:00:00",
            "task_summary": "Task received with 1 target(s). Requested output format: json.",
            "task_type": "ecommerce_scraping",
            "complexity_level": "medium",
            "complexity_score": 33,
            "bid_recommendation": "good_fit",
            "price_min": 120,
            "price_max": 320,
        }
    ]

    monkeypatch.setattr(main_module, "fetch_history", lambda limit=20: sample_rows)

    response = client.get("/history?limit=5")
    assert response.status_code == 200

    payload = response.json()
    assert payload["status"] == "ok"
    assert len(payload["items"]) == 1
    assert payload["items"][0]["id"] == 11
    assert payload["items"][0]["task_type"] == "ecommerce_scraping"
    assert payload["items"][0]["complexity_score"] == 33


def test_history_detail_returns_full_evaluation(client, main_module, monkeypatch):
    sample_item = {
        "id": 7,
        "created_at": "2026-03-18 18:10:00",
        "request": {
            "task_text": "Scrape product title, price and url",
            "targets": ["https://books.toscrape.com/"],
            "desired_fields": ["title", "price", "url"],
            "output_format": "json",
        },
        "report": {
            "task_summary": "Task received with 1 target(s).",
            "task_analysis": {"task_type": "ecommerce_scraping"},
        },
    }

    monkeypatch.setattr(main_module, "fetch_evaluation_by_id", lambda evaluation_id: sample_item)

    response = client.get("/history/7")
    assert response.status_code == 200

    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["evaluation_id"] == 7
    assert payload["request"]["desired_fields"] == ["title", "price", "url"]
    assert payload["report"]["task_analysis"]["task_type"] == "ecommerce_scraping"


def test_history_detail_returns_404_for_missing_item(client, main_module, monkeypatch):
    monkeypatch.setattr(main_module, "fetch_evaluation_by_id", lambda evaluation_id: None)

    response = client.get("/history/9999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Evaluation not found"


def test_download_returns_export_file(client, monkeypatch, tmp_path):
    exports_dir = tmp_path / "data" / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)

    filename = "sample_export.json"
    expected_bytes = b'{"status":"ok","records":[{"title":"Book"}]}'
    (exports_dir / filename).write_bytes(expected_bytes)

    monkeypatch.chdir(tmp_path)

    response = client.get(f"/download/{filename}")
    assert response.status_code == 200
    assert response.content == expected_bytes

    disposition = response.headers.get("content-disposition", "")
    assert filename in disposition


def test_download_returns_404_for_missing_file(client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    Path("data/exports").mkdir(parents=True, exist_ok=True)

    response = client.get("/download/missing_export.json")
    assert response.status_code == 404
    assert response.json()["detail"] == "File not found"


@pytest.mark.skip(reason="Current uploaded main.py does not expose /pipeline/history yet.")
def test_pipeline_history_placeholder():
    assert True
