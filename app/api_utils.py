from __future__ import annotations

from urllib.parse import urlparse

_WEAK_EXACT_PATHS = {
    "/api",
    "/api/v1",
    "/api/v2",
    "/api/v3",
    "/graphql",
    "/api/graphql",
    "/wp-json",
    "/wp-json/wp",
    "/wp-json/wp/v2",
}


def is_weak_api_url(url: str | None) -> bool:
    parsed = urlparse(str(url or "").strip().lower())
    path = (parsed.path or "/").strip().rstrip("/")
    if path in _WEAK_EXACT_PATHS:
        return True
    if path.startswith("/wp-json"):
        return True
    return False


def is_strong_api_plan(plan) -> bool:
    if plan is None:
        return False
    endpoint = str(plan.endpoint_url or "").strip().lower()
    if not endpoint or endpoint == "embedded_json":
        return False
    return not is_weak_api_url(endpoint)
