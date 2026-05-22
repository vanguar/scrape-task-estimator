from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

from app.orchestrator import Orchestrator
from app.schemas import EvaluateRequest


pytestmark = [pytest.mark.asyncio]


class _LocalXHRHandler(BaseHTTPRequestHandler):
    server_version = "LocalXHRFixture/1.0"

    def log_message(self, format: str, *args) -> None:
        # Тестовый сервер молчит, чтобы не засорять вывод pytest
        return

    def _send_text(self, status: int, body: str, content_type: str) -> None:
        raw = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_json(self, status: int, payload: dict) -> None:
        self._send_text(status, json.dumps(payload), "application/json; charset=utf-8")

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path == "/":
            html = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Dashboard</title>
</head>
<body>
  <div id="root">Loading...</div>
  <script src="/assets/app.js"></script>
</body>
</html>
""".strip()
            self._send_text(200, html, "text/html; charset=utf-8")
            return

        if path == "/assets/app.js":
            # Важно:
            # тут НЕТ явной строки "/backend/feed?page=1"
            # чтобы script_pattern / js regex не могли просто угадать endpoint.
            js = """
(() => {
  const base = "/backend";
  const left = "fe";
  const right = "ed";
  const pageNo = "1";

  const endpoint = `${base}/${left}${right}?page=${pageNo}`;

  fetch(endpoint, {
    headers: { "Accept": "application/json" }
  })
    .then((r) => r.json())
    .then((payload) => {
      const root = document.getElementById("root");
      if (!root) return;
      const rows = Array.isArray(payload.entries) ? payload.entries : [];
      root.textContent = `${rows.length} rows loaded`;
    })
    .catch(() => {
      const root = document.getElementById("root");
      if (root) root.textContent = "load failed";
    });
})();
""".strip()
            self._send_text(200, js, "application/javascript; charset=utf-8")
            return

        if path == "/backend/feed":
            page = query.get("page", ["1"])[0]

            if page == "1":
                payload = {
                    "page": 1,
                    "has_more": False,
                    "entries": [
                        {
                            "headline": "Local row A",
                            "author": "Tester One",
                            "url": "http://example.test/a",
                        },
                        {
                            "headline": "Local row B",
                            "author": "Tester Two",
                            "url": "http://example.test/b",
                        },
                    ],
                }
            else:
                payload = {
                    "page": int(page) if page.isdigit() else 2,
                    "has_more": False,
                    "entries": [],
                }

            self._send_json(200, payload)
            return

        self._send_text(404, "not found", "text/plain; charset=utf-8")


@pytest.fixture
def local_xhr_demo_server() -> str:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _LocalXHRHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    host, port = server.server_address
    base_url = f"http://{host}:{port}"

    try:
        yield base_url
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


@pytest.mark.timeout(120)
async def test_local_js_page_forces_browser_network_api_discovery(
    local_xhr_demo_server: str,
) -> None:
    orchestrator = Orchestrator()

    request = EvaluateRequest(
        task_text="Scrape title, author and url from local JS-heavy page",
        targets=[f"{local_xhr_demo_server}/"],
        desired_fields=["title", "author", "url"],
        output_format="json",
    )

    evaluation, exploration, build_result, strategy_decision, runner_result, cleaning_result, _stage_timings = (
        await orchestrator.run_full_pipeline(request)
    )

    assert evaluation["task_analysis"]["task_type"] == "generic_web_scraping"
    assert runner_result.status in {"ok", "partial"}
    assert cleaning_result.status in {"ok", "partial"}

    assert runner_result.stats.records_extracted > 0
    assert cleaning_result.quality_report.output_records > 0

    plan = build_result.config.api_extraction_plan
    assert plan is not None, "Expected api_extraction_plan to be created"
    assert "/backend/feed" in str(plan.endpoint_url), f"Unexpected endpoint: {plan.endpoint_url!r}"
    assert plan.records_path == "entries", f"Unexpected records_path: {plan.records_path!r}"

    assert build_result.config.runtime_mode == "api", (
        f"Expected final runtime_mode='api', got {build_result.config.runtime_mode!r}"
    )

    assert strategy_decision is not None
    assert strategy_decision.chosen_runtime_mode == "api", (
        f"Expected chosen_runtime_mode='api', got {strategy_decision.chosen_runtime_mode!r}"
    )

    notes_blob = " | ".join(str(note) for note in (build_result.config.notes or []))

    assert "Browser network discovery found" in notes_blob, notes_blob
    assert "source=browser_network" in notes_blob, notes_blob
    assert "verdict=accepted" in notes_blob, notes_blob
    assert "reject_reason=js_scanned_no_api" in notes_blob, notes_blob
    assert "source=heuristic_guess" not in notes_blob, notes_blob

    preview = cleaning_result.export_bundle.records[:5]
    assert preview, "Expected at least one cleaned record"

    first = preview[0]
    assert first.get("title"), f"title missing: {first}"
    assert first.get("author"), f"author missing: {first}"
    assert first.get("url"), f"url missing: {first}"

    budget_notes = [
        str(note) for note in build_result.config.notes
        if str(note).startswith("Budget hits:")
    ]
    assert budget_notes, (
        f"Expected Budget hits note in config.notes, got: "
        f"{build_result.config.notes[-10:]}"
    )

    budget_note = budget_notes[-1]
    assert "max_output_records=ok" in budget_note, budget_note
    assert "max_listing_pages=ok" in budget_note, budget_note
    assert "max_detail_pages=ok" in budget_note, budget_note