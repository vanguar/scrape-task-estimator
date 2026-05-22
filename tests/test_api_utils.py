from __future__ import annotations

import pytest
from app.api_utils import is_weak_api_url, is_strong_api_plan


class _FakePlan:
    def __init__(self, endpoint_url: str | None):
        self.endpoint_url = endpoint_url


# --- is_weak_api_url ---

@pytest.mark.parametrize("url", [
    "https://example.com/api",
    "https://example.com/api/v1",
    "https://example.com/api/v2",
    "https://example.com/api/v3",
    "https://example.com/graphql",
    "https://example.com/api/graphql",
    "https://example.com/wp-json",
    "https://example.com/wp-json/wp",
    "https://example.com/wp-json/wp/v2",
    "https://example.com/wp-json/anything/deeper",
])
def test_is_weak_api_url_returns_true(url: str) -> None:
    assert is_weak_api_url(url) is True


@pytest.mark.parametrize("url", [
    "https://example.com/api/products",
    "https://example.com/api/v1/items",
    "https://dummyjson.com/products",
    "https://quotes.toscrape.com/api/quotes",
    "https://example.com/graphql/query",
    None,
    "",
])
def test_is_weak_api_url_returns_false(url) -> None:
    assert is_weak_api_url(url) is False


# --- is_strong_api_plan ---

def test_is_strong_api_plan_none() -> None:
    assert is_strong_api_plan(None) is False


def test_is_strong_api_plan_empty_endpoint() -> None:
    assert is_strong_api_plan(_FakePlan("")) is False


def test_is_strong_api_plan_embedded_json() -> None:
    assert is_strong_api_plan(_FakePlan("embedded_json")) is False


def test_is_strong_api_plan_weak_url() -> None:
    assert is_strong_api_plan(_FakePlan("https://example.com/api")) is False
    assert is_strong_api_plan(_FakePlan("https://example.com/wp-json")) is False


def test_is_strong_api_plan_real_endpoint() -> None:
    assert is_strong_api_plan(_FakePlan("https://dummyjson.com/products")) is True
    assert is_strong_api_plan(_FakePlan("https://example.com/api/v1/listings")) is True
