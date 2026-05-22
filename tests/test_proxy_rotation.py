from __future__ import annotations

import pytest

import app.runner.http_client as http_client_module
import app.runner.browser_runner as browser_runner_module
from app.runner.http_client import _choose_proxy, _parse_pool
from app.runner.browser_runner import (
    _build_playwright_proxy,
    _choose_browser_proxy,
    _STEALTH_AVAILABLE,
)


# ---------------------------------------------------------------------------
# _parse_pool
# ---------------------------------------------------------------------------

def test_parse_pool_splits_on_pipe_pipe() -> None:
    result = _parse_pool("http://a:1||http://b:2||http://c:3")
    assert result == ["http://a:1", "http://b:2", "http://c:3"]


def test_parse_pool_strips_whitespace() -> None:
    result = _parse_pool("  http://a:1  ||  http://b:2  ")
    assert result == ["http://a:1", "http://b:2"]


def test_parse_pool_empty_string_returns_empty() -> None:
    assert _parse_pool("") == []


def test_parse_pool_filters_blank_segments() -> None:
    result = _parse_pool("http://a:1||||http://b:2")
    assert result == ["http://a:1", "http://b:2"]


# ---------------------------------------------------------------------------
# _choose_proxy (http_client)
# ---------------------------------------------------------------------------

def test_choose_proxy_returns_none_when_disabled(monkeypatch) -> None:
    monkeypatch.setattr(http_client_module.settings, "proxy_rotation_enabled", False)
    monkeypatch.setattr(http_client_module.settings, "proxy_list", "http://p1:8080||http://p2:8080")
    assert _choose_proxy() is None


def test_choose_proxy_returns_none_when_list_empty(monkeypatch) -> None:
    monkeypatch.setattr(http_client_module.settings, "proxy_rotation_enabled", True)
    monkeypatch.setattr(http_client_module.settings, "proxy_list", "")
    assert _choose_proxy() is None


def test_choose_proxy_returns_item_from_pool(monkeypatch) -> None:
    monkeypatch.setattr(http_client_module.settings, "proxy_rotation_enabled", True)
    monkeypatch.setattr(http_client_module.settings, "proxy_list", "http://p1:8080||http://p2:8080")
    proxy = _choose_proxy()
    assert proxy in ("http://p1:8080", "http://p2:8080")


def test_choose_proxy_single_item_always_returned(monkeypatch) -> None:
    monkeypatch.setattr(http_client_module.settings, "proxy_rotation_enabled", True)
    monkeypatch.setattr(http_client_module.settings, "proxy_list", "http://only:9999")
    assert _choose_proxy() == "http://only:9999"


# ---------------------------------------------------------------------------
# RunnerHttpClient passes proxy to httpx
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_http_client_passes_proxy_when_enabled(monkeypatch) -> None:
    monkeypatch.setattr(http_client_module.settings, "proxy_rotation_enabled", True)
    monkeypatch.setattr(http_client_module.settings, "proxy_list", "http://testproxy:3128")
    monkeypatch.setattr(http_client_module.random, "choice", lambda seq: seq[0])

    captured: dict = {}

    import httpx

    original_init = httpx.AsyncClient.__init__

    def patched_init(self, *args, **kwargs):
        captured["proxy"] = kwargs.get("proxy")
        original_init(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", patched_init)

    from app.runner.http_client import RunnerHttpClient
    async with RunnerHttpClient(polite_delay_ms=0):
        pass

    assert captured.get("proxy") == "http://testproxy:3128"


@pytest.mark.asyncio
async def test_http_client_no_proxy_when_disabled(monkeypatch) -> None:
    monkeypatch.setattr(http_client_module.settings, "proxy_rotation_enabled", False)

    captured: dict = {}

    import httpx

    original_init = httpx.AsyncClient.__init__

    def patched_init(self, *args, **kwargs):
        captured["proxy"] = kwargs.get("proxy")
        original_init(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", patched_init)

    from app.runner.http_client import RunnerHttpClient
    async with RunnerHttpClient(polite_delay_ms=0):
        pass

    assert captured.get("proxy") is None


# ---------------------------------------------------------------------------
# _build_playwright_proxy
# ---------------------------------------------------------------------------

def test_build_playwright_proxy_simple_url() -> None:
    result = _build_playwright_proxy("http://proxy.example.com:8080")
    assert result is not None
    assert result["server"] == "http://proxy.example.com:8080"
    assert "username" not in result
    assert "password" not in result


def test_build_playwright_proxy_with_credentials() -> None:
    result = _build_playwright_proxy("http://alice:secret@proxy.example.com:8080")
    assert result is not None
    assert result["server"] == "http://proxy.example.com:8080"
    assert result["username"] == "alice"
    assert result["password"] == "secret"


def test_build_playwright_proxy_socks5() -> None:
    result = _build_playwright_proxy("socks5://proxy.example.com:1080")
    assert result is not None
    assert result["server"] == "socks5://proxy.example.com:1080"


def test_build_playwright_proxy_empty_returns_none() -> None:
    assert _build_playwright_proxy("") is None


# ---------------------------------------------------------------------------
# _choose_browser_proxy
# ---------------------------------------------------------------------------

def test_choose_browser_proxy_returns_none_when_disabled(monkeypatch) -> None:
    monkeypatch.setattr(browser_runner_module.settings, "proxy_rotation_enabled", False)
    monkeypatch.setattr(browser_runner_module.settings, "proxy_list", "http://p1:8080||http://p2:8080")
    assert _choose_browser_proxy() is None


def test_choose_browser_proxy_returns_dict_when_enabled(monkeypatch) -> None:
    monkeypatch.setattr(browser_runner_module.settings, "proxy_rotation_enabled", True)
    monkeypatch.setattr(browser_runner_module.settings, "proxy_list", "http://p1:8080")
    result = _choose_browser_proxy()
    assert result is not None
    assert result["server"] == "http://p1:8080"


def test_choose_browser_proxy_returns_none_for_empty_list(monkeypatch) -> None:
    monkeypatch.setattr(browser_runner_module.settings, "proxy_rotation_enabled", True)
    monkeypatch.setattr(browser_runner_module.settings, "proxy_list", "")
    assert _choose_browser_proxy() is None


# ---------------------------------------------------------------------------
# Windows adaptive runtime guard removed
# ---------------------------------------------------------------------------

def test_adaptive_browser_runtime_allowed_on_all_platforms() -> None:
    from app.runtime_switcher import _adaptive_browser_runtime_allowed
    assert _adaptive_browser_runtime_allowed() is True


# ---------------------------------------------------------------------------
# Stealth availability
# ---------------------------------------------------------------------------

def test_playwright_stealth_is_available() -> None:
    assert _STEALTH_AVAILABLE is True
