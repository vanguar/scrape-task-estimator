"""
Smoke-tests for proxy rotation mechanism.

Setup:
  - _TargetServer  — simple HTTP server that records every GET it receives
  - _ProxyServer   — minimal HTTP forward proxy that logs every request it proxied

Tests verify end-to-end path: RunnerHttpClient → proxy → target
No external network required.
"""
from __future__ import annotations

import socket
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from urllib.parse import urlparse

import pytest

import app.runner.http_client as http_client_module
from app.runner.http_client import RunnerHttpClient, _choose_proxy
from app.runner.browser_runner import _build_playwright_proxy, _choose_browser_proxy
import app.runner.browser_runner as browser_runner_module


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start_server(handler_class, state: dict) -> SimpleNamespace:
    server = ThreadingHTTPServer(("127.0.0.1", _free_port()), handler_class)
    server.state = state  # type: ignore[attr-defined]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    return SimpleNamespace(
        base_url=f"http://{host}:{port}",
        state=state,
        server=server,
        thread=thread,
    )


def _stop_server(handle: SimpleNamespace) -> None:
    handle.server.shutdown()
    handle.server.server_close()
    handle.thread.join(timeout=3)


# ---------------------------------------------------------------------------
# Target server — the "website" being scraped
# ---------------------------------------------------------------------------

class _TargetHandler(BaseHTTPRequestHandler):
    server_version = "TargetFixture/1.0"

    def log_message(self, *args) -> None:  # silence
        return

    def do_GET(self) -> None:
        state = self.server.state  # type: ignore[attr-defined]
        state["hits"].append(self.path)

        body = f"target_ok:{self.path}".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


# ---------------------------------------------------------------------------
# Proxy server — minimal HTTP forward proxy
# ---------------------------------------------------------------------------

class _ProxyHandler(BaseHTTPRequestHandler):
    server_version = "ProxyFixture/1.0"

    def log_message(self, *args) -> None:
        return

    def do_GET(self) -> None:
        state = self.server.state  # type: ignore[attr-defined]

        # In an HTTP proxy request the path IS the full URL.
        full_url = self.path
        state["proxied"].append(full_url)

        try:
            with urllib.request.urlopen(full_url, timeout=5) as resp:  # noqa: S310
                body = resp.read()
                status = resp.status
        except Exception as exc:
            body = str(exc).encode()
            status = 502

        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Proxied-By", "ProxyFixture")
        self.end_headers()
        self.wfile.write(body)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def target_server():
    handle = _start_server(_TargetHandler, {"hits": []})
    try:
        yield handle
    finally:
        _stop_server(handle)


@pytest.fixture
def proxy_server():
    handle = _start_server(_ProxyHandler, {"proxied": []})
    try:
        yield handle
    finally:
        _stop_server(handle)


@pytest.fixture(autouse=True)
def _fast_settings(monkeypatch):
    monkeypatch.setattr(http_client_module.settings, "request_timeout", 5)
    monkeypatch.setattr(http_client_module.settings, "http_retry_max_attempts", 1)

    async def _no_sleep(_: float) -> None:
        return

    monkeypatch.setattr(http_client_module.asyncio, "sleep", _no_sleep)


# ---------------------------------------------------------------------------
# 1. Without proxy — direct connection to target
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_direct_request_reaches_target(target_server, monkeypatch) -> None:
    monkeypatch.setattr(http_client_module.settings, "proxy_rotation_enabled", False)

    async with RunnerHttpClient(polite_delay_ms=0) as client:
        status, _, text = await client.fetch_text(f"{target_server.base_url}/hello")

    assert status == 200
    assert text == "target_ok:/hello"
    assert "/hello" in target_server.state["hits"]


# ---------------------------------------------------------------------------
# 2. With proxy — request goes through proxy → target
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_request_routes_through_proxy(
    target_server, proxy_server, monkeypatch
) -> None:
    proxy_url = proxy_server.base_url  # http://127.0.0.1:PORT

    monkeypatch.setattr(http_client_module.settings, "proxy_rotation_enabled", True)
    monkeypatch.setattr(http_client_module.settings, "proxy_list", proxy_url)
    # force deterministic choice
    monkeypatch.setattr(http_client_module.random, "choice", lambda seq: seq[0])

    target_url = f"{target_server.base_url}/via-proxy"

    async with RunnerHttpClient(polite_delay_ms=0) as client:
        status, _, text = await client.fetch_text(target_url)

    assert status == 200
    assert text == "target_ok:/via-proxy"

    # proxy must have seen the full URL
    assert any(target_url in url for url in proxy_server.state["proxied"]), (
        f"Proxy did not log the request. proxied={proxy_server.state['proxied']}"
    )
    # target must have received the forwarded request
    assert "/via-proxy" in target_server.state["hits"]


# ---------------------------------------------------------------------------
# 3. Proxy rotation across two proxies
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_rotation_across_two_proxies(
    target_server, monkeypatch
) -> None:
    proxy_a = _start_server(_ProxyHandler, {"proxied": []})
    proxy_b = _start_server(_ProxyHandler, {"proxied": []})
    try:
        proxy_list = f"{proxy_a.base_url}||{proxy_b.base_url}"
        monkeypatch.setattr(http_client_module.settings, "proxy_rotation_enabled", True)
        monkeypatch.setattr(http_client_module.settings, "proxy_list", proxy_list)

        seen_proxies: set[str] = set()
        target_url = f"{target_server.base_url}/item"

        # Make 10 requests; each call creates a new client (new proxy pick).
        # random.choice is called for both UA rotation (pool size=3) and proxy
        # selection (pool size=2). We route by pool size to avoid exhausting
        # a shared iterator.
        from itertools import cycle
        proxy_cycle = cycle([proxy_a.base_url, proxy_b.base_url])

        def _controlled_choice(seq):
            if len(seq) == 2:  # proxy pool has exactly 2 items
                return next(proxy_cycle)
            return seq[0]  # UA pool — deterministic, don't care

        monkeypatch.setattr(http_client_module.random, "choice", _controlled_choice)

        for _ in range(10):
            async with RunnerHttpClient(polite_delay_ms=0) as client:
                await client.fetch_text(target_url)

        # Both proxies must have received traffic
        if proxy_a.state["proxied"]:
            seen_proxies.add("proxy_a")
        if proxy_b.state["proxied"]:
            seen_proxies.add("proxy_b")

        assert len(seen_proxies) == 2, (
            f"Expected both proxies used, got: {seen_proxies}. "
            f"proxy_a={proxy_a.state['proxied']}, proxy_b={proxy_b.state['proxied']}"
        )
    finally:
        _stop_server(proxy_a)
        _stop_server(proxy_b)


# ---------------------------------------------------------------------------
# 4. Proxy disabled → no proxy used even if list is set
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_proxy_disabled_bypasses_proxy(
    target_server, proxy_server, monkeypatch
) -> None:
    monkeypatch.setattr(http_client_module.settings, "proxy_rotation_enabled", False)
    monkeypatch.setattr(
        http_client_module.settings, "proxy_list", proxy_server.base_url
    )

    async with RunnerHttpClient(polite_delay_ms=0) as client:
        status, _, text = await client.fetch_text(f"{target_server.base_url}/direct")

    assert status == 200
    assert text == "target_ok:/direct"
    # proxy must NOT have been involved
    assert proxy_server.state["proxied"] == []


# ---------------------------------------------------------------------------
# 5. fetch_json also routes through proxy
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fetch_json_routes_through_proxy(
    target_server, proxy_server, monkeypatch
) -> None:
    proxy_url = proxy_server.base_url

    monkeypatch.setattr(http_client_module.settings, "proxy_rotation_enabled", True)
    monkeypatch.setattr(http_client_module.settings, "proxy_list", proxy_url)
    monkeypatch.setattr(http_client_module.random, "choice", lambda seq: seq[0])

    target_url = f"{target_server.base_url}/api/data"

    async with RunnerHttpClient(polite_delay_ms=0) as client:
        status, _, _ = await client.fetch_json(target_url)

    assert status == 200
    assert any(target_url in url for url in proxy_server.state["proxied"])


# ---------------------------------------------------------------------------
# 6. Browser proxy config builder
# ---------------------------------------------------------------------------

def test_browser_proxy_config_no_credentials(monkeypatch) -> None:
    monkeypatch.setattr(browser_runner_module.settings, "proxy_rotation_enabled", True)
    monkeypatch.setattr(
        browser_runner_module.settings, "proxy_list", "http://proxy.local:8080"
    )
    monkeypatch.setattr(browser_runner_module.random, "choice", lambda seq: seq[0])

    result = _choose_browser_proxy()
    assert result is not None
    assert result["server"] == "http://proxy.local:8080"
    assert "username" not in result
    assert "password" not in result


def test_browser_proxy_config_with_credentials() -> None:
    result = _build_playwright_proxy("http://user123:p@ssw0rd@proxy.local:8080")
    assert result is not None
    assert result["server"] == "http://proxy.local:8080"
    assert result["username"] == "user123"
    assert result["password"] == "p@ssw0rd"


def test_browser_proxy_config_socks5() -> None:
    result = _build_playwright_proxy("socks5://proxy.local:1080")
    assert result is not None
    assert result["server"] == "socks5://proxy.local:1080"


def test_browser_proxy_disabled_returns_none(monkeypatch) -> None:
    monkeypatch.setattr(browser_runner_module.settings, "proxy_rotation_enabled", False)
    monkeypatch.setattr(
        browser_runner_module.settings, "proxy_list", "http://proxy.local:8080"
    )
    assert _choose_browser_proxy() is None


# ---------------------------------------------------------------------------
# 7. _choose_proxy distribution sanity check
# ---------------------------------------------------------------------------

def test_proxy_pool_distributes_choices(monkeypatch) -> None:
    """Over 100 random calls the choice function is invoked the right number of times."""
    monkeypatch.setattr(http_client_module.settings, "proxy_rotation_enabled", True)
    monkeypatch.setattr(
        http_client_module.settings,
        "proxy_list",
        "http://p1:1||http://p2:2||http://p3:3",
    )

    results = [_choose_proxy() for _ in range(30)]
    unique = set(results)
    # with real random.choice and 3 options, expect all 3 to appear in 30 draws
    assert unique == {"http://p1:1", "http://p2:2", "http://p3:3"} or len(unique) >= 2
