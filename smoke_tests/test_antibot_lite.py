from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

import app.runner.http_client as http_client_module
import app.probes.http_probe as probe_module
from app.runner.http_client import RunnerHttpClient


class _AntiBotLiteHandler(BaseHTTPRequestHandler):
    server_version = "AntiBotLiteFixture/1.0"

    def log_message(self, format: str, *args) -> None:
        return

    def _send_text(
        self,
        status: int,
        body: str,
        content_type: str = "text/plain; charset=utf-8",
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        raw = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(raw)

    def _send_json(
        self,
        status: int,
        payload: dict,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self._send_text(
            status,
            json.dumps(payload),
            content_type="application/json; charset=utf-8",
            extra_headers=extra_headers,
        )

    def do_GET(self) -> None:
        state = self.server.state  # type: ignore[attr-defined]
        path = self.path.split("?", 1)[0]

        state["request_counts"][path] = state["request_counts"].get(path, 0) + 1
        state["seen_user_agents"].setdefault(path, []).append(
            self.headers.get("User-Agent", "")
        )

        if path == "/retry-429-text":
            hit = state["request_counts"][path]
            if hit == 1:
                self._send_text(429, "rate limited")
            else:
                self._send_text(200, "ok after retry")
            return

        if path == "/retry-after-json":
            hit = state["request_counts"][path]
            if hit == 1:
                self._send_json(
                    429,
                    {"error": "rate limited"},
                    extra_headers={"Retry-After": "3"},
                )
            else:
                self._send_json(200, {"ok": True, "items": [1, 2]})
            return

        if path == "/retry-503-probe":
            hit = state["request_counts"][path]
            if hit == 1:
                self._send_text(
                    503,
                    "<html><head><title>Busy</title></head><body>temporarily unavailable</body></html>",
                    content_type="text/html; charset=utf-8",
                )
            else:
                self._send_text(
                    200,
                    "<html><head><title>Recovered</title></head><body><a href='/item/1'>item</a></body></html>",
                    content_type="text/html; charset=utf-8",
                )
            return

        if path == "/always-403":
            self._send_text(
                403,
                "<html><head><title>Blocked</title></head>"
                "<body>Access denied. Attention required. Verify you are human.</body></html>",
                content_type="text/html; charset=utf-8",
            )
            return

        if path in {"/ua-runner", "/ua-probe"}:
            self._send_text(200, "ua ok")
            return

        self._send_text(404, "not found")


@pytest.fixture
def antibot_demo_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _AntiBotLiteHandler)
    server.state = {
        "request_counts": {},
        "seen_user_agents": {},
    }

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    host, port = server.server_address
    handle = SimpleNamespace(
        base_url=f"http://{host}:{port}",
        state=server.state,
    )

    try:
        yield handle
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


@pytest.fixture(autouse=True)
def fast_retry_settings(monkeypatch):
    monkeypatch.setattr(http_client_module.settings, "http_retry_max_attempts", 3)
    monkeypatch.setattr(http_client_module.settings, "http_retry_base_delay_seconds", 1.0)
    monkeypatch.setattr(http_client_module.settings, "http_retry_max_delay_seconds", 8.0)
    monkeypatch.setattr(http_client_module.settings, "http_retry_on_statuses", "403,429,500,502,503,504")
    monkeypatch.setattr(http_client_module.settings, "request_timeout", 5)

    monkeypatch.setattr(probe_module.settings, "request_timeout", 5)


@pytest.mark.asyncio
async def test_runner_http_client_fetch_text_retries_on_429_then_succeeds(
    antibot_demo_server,
    monkeypatch,
) -> None:
    sleep_calls: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleep_calls.append(float(delay))

    monkeypatch.setattr(http_client_module.asyncio, "sleep", fake_sleep)

    async with RunnerHttpClient(polite_delay_ms=0) as client:
        status_code, final_url, text = await client.fetch_text(
            f"{antibot_demo_server.base_url}/retry-429-text"
        )

    assert status_code == 200
    assert final_url.endswith("/retry-429-text")
    assert text == "ok after retry"
    assert antibot_demo_server.state["request_counts"]["/retry-429-text"] == 2
    assert 1.0 in sleep_calls


@pytest.mark.asyncio
async def test_runner_http_client_fetch_json_honors_retry_after_header(
    antibot_demo_server,
    monkeypatch,
) -> None:
    sleep_calls: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleep_calls.append(float(delay))

    monkeypatch.setattr(http_client_module.asyncio, "sleep", fake_sleep)

    async with RunnerHttpClient(polite_delay_ms=0) as client:
        status_code, final_url, payload = await client.fetch_json(
            f"{antibot_demo_server.base_url}/retry-after-json"
        )

    assert status_code == 200
    assert final_url.endswith("/retry-after-json")
    assert payload == {"ok": True, "items": [1, 2]}
    assert antibot_demo_server.state["request_counts"]["/retry-after-json"] == 2
    assert 3.0 in sleep_calls


@pytest.mark.asyncio
async def test_probe_url_retries_on_503_then_recovers(
    antibot_demo_server,
    monkeypatch,
) -> None:
    sleep_calls: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleep_calls.append(float(delay))

    monkeypatch.setattr(probe_module.asyncio, "sleep", fake_sleep)

    result = await probe_module.probe_url(
        f"{antibot_demo_server.base_url}/retry-503-probe"
    )

    assert result.error is None
    assert result.status_code == 200
    assert result.final_url.endswith("/retry-503-probe")
    assert result.is_html is True
    assert result.title == "Recovered"
    assert antibot_demo_server.state["request_counts"]["/retry-503-probe"] == 2
    assert 1.0 in sleep_calls


@pytest.mark.asyncio
async def test_probe_url_marks_persistent_403_as_antibot(
    antibot_demo_server,
    monkeypatch,
) -> None:
    sleep_calls: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleep_calls.append(float(delay))

    monkeypatch.setattr(probe_module.asyncio, "sleep", fake_sleep)

    result = await probe_module.probe_url(
        f"{antibot_demo_server.base_url}/always-403"
    )

    assert result.error is None
    assert result.status_code == 403
    assert result.anti_bot_hint is True
    assert "anti_bot_hint" in result.detected_signals
    assert "http_403" in result.detected_signals
    assert antibot_demo_server.state["request_counts"]["/always-403"] == 3
    assert 1.0 in sleep_calls
    assert 2.0 in sleep_calls


@pytest.mark.asyncio
async def test_user_agent_rotation_applies_to_runner_and_probe(
    antibot_demo_server,
    monkeypatch,
) -> None:
    async def fake_sleep(_delay: float) -> None:
        return

    monkeypatch.setattr(http_client_module.asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(probe_module.asyncio, "sleep", fake_sleep)

    monkeypatch.setattr(http_client_module.settings, "user_agent_rotation_enabled", True)
    monkeypatch.setattr(http_client_module.settings, "user_agent_pool", "UA-Alpha||UA-Beta")
    monkeypatch.setattr(http_client_module.settings, "user_agent", "UA-Default")
    monkeypatch.setattr(http_client_module.random, "choice", lambda seq: "UA-Beta")

    async with RunnerHttpClient(polite_delay_ms=0) as client:
        status_code, _, _ = await client.fetch_text(
            f"{antibot_demo_server.base_url}/ua-runner"
        )
    assert status_code == 200

    probe_result = await probe_module.probe_url(
        f"{antibot_demo_server.base_url}/ua-probe"
    )
    assert probe_result.status_code == 200

    runner_ua = antibot_demo_server.state["seen_user_agents"]["/ua-runner"][-1]
    probe_ua = antibot_demo_server.state["seen_user_agents"]["/ua-probe"][-1]

    assert runner_ua == "UA-Beta"
    assert probe_ua == "UA-Beta"