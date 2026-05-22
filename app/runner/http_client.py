from __future__ import annotations
import ssl
import asyncio
import random

import certifi
import httpx

from app.config import settings

def _parse_pool(raw: str) -> list[str]:
    items = [item.strip() for item in str(raw or "").split("||")]
    return [item for item in items if item]


# Keep the old name as an alias so existing call-sites don't break.
def _parse_user_agent_pool(raw: str) -> list[str]:
    return _parse_pool(raw)


def _choose_user_agent() -> str:
    if not settings.user_agent_rotation_enabled:
        return settings.user_agent

    pool = _parse_pool(settings.user_agent_pool)
    if not pool:
        return settings.user_agent

    return random.choice(pool)


def _choose_proxy() -> str | None:
    """Return a random proxy URL from the pool, or None if rotation is disabled."""
    if not settings.proxy_rotation_enabled:
        return None
    pool = _parse_pool(settings.proxy_list)
    if not pool:
        return None
    return random.choice(pool)


def _retry_statuses() -> set[int]:
    result: set[int] = set()
    for item in str(settings.http_retry_on_statuses or "").split(","):
        item = item.strip()
        if not item:
            continue
        try:
            result.add(int(item))
        except ValueError:
            continue
    return result


def _retry_delay_seconds(attempt: int, retry_after_header: str | None = None) -> float:
    if retry_after_header:
        try:
            retry_after_value = float(retry_after_header.strip())
            if retry_after_value > 0:
                return min(retry_after_value, settings.http_retry_max_delay_seconds)
        except Exception:
            pass

    delay = settings.http_retry_base_delay_seconds * (2 ** attempt)
    return min(delay, settings.http_retry_max_delay_seconds)


class RunnerHttpClient:
    def __init__(self, polite_delay_ms: int = 1200) -> None:
        self.polite_delay_ms = polite_delay_ms
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "RunnerHttpClient":
        headers = {
            "User-Agent": _choose_user_agent(),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            # Accept-Encoding is intentionally omitted: httpx manages
            # compression negotiation and transparent decompression internally.
            # Setting it manually breaks decompression on some servers.
            "DNT": "1",
            "Upgrade-Insecure-Requests": "1",
        }

        ssl_context = ssl.create_default_context(cafile=certifi.where())
        proxy = _choose_proxy()

        self._client = httpx.AsyncClient(
            timeout=settings.request_timeout,
            headers=headers,
            follow_redirects=True,
            verify=ssl_context,
            proxy=proxy,
        )
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def fetch_text(
        self,
        url: str,
        *,
        retries: int | None = None,
        retry_delay_seconds: float | None = None,
    ) -> tuple[int | None, str, str]:
        if self._client is None:
            raise RuntimeError("RunnerHttpClient must be used via async context manager.")

        max_attempts = retries if retries is not None else settings.http_retry_max_attempts
        retry_statuses = _retry_statuses()
        last_exc: Exception | None = None

        for attempt in range(max_attempts):
            try:
                response = await self._client.get(url)
                await asyncio.sleep(self.polite_delay_ms / 1000)

                status_code = response.status_code
                final_url = str(response.url)
                text = response.text

                if status_code in retry_statuses and attempt < max_attempts - 1:
                    delay = _retry_delay_seconds(
                        attempt,
                        response.headers.get("Retry-After"),
                    )
                    await asyncio.sleep(delay)
                    continue

                return status_code, final_url, text

            except (httpx.ConnectTimeout, httpx.ReadTimeout, httpx.ConnectError) as exc:
                last_exc = exc
                if attempt >= max_attempts - 1:
                    raise
                delay = retry_delay_seconds if retry_delay_seconds is not None else _retry_delay_seconds(attempt)
                await asyncio.sleep(delay)

        if last_exc:
            raise last_exc

        raise RuntimeError("Unexpected fetch_text state.")

    async def fetch_json(
        self,
        url: str,
        *,
        params: dict | None = None,
        retries: int | None = None,
        retry_delay_seconds: float | None = None,
    ) -> tuple[int | None, str, object]:
        if self._client is None:
            raise RuntimeError("RunnerHttpClient must be used via async context manager.")

        max_attempts = retries if retries is not None else settings.http_retry_max_attempts
        retry_statuses = _retry_statuses()
        last_exc: Exception | None = None

        for attempt in range(max_attempts):
            try:
                response = await self._client.get(url, params=params)
                await asyncio.sleep(self.polite_delay_ms / 1000)

                status_code = response.status_code
                final_url = str(response.url)

                try:
                    payload = response.json()
                except Exception:
                    payload = {}

                if status_code in retry_statuses and attempt < max_attempts - 1:
                    delay = _retry_delay_seconds(
                        attempt,
                        response.headers.get("Retry-After"),
                    )
                    await asyncio.sleep(delay)
                    continue

                return status_code, final_url, payload

            except (httpx.ConnectTimeout, httpx.ReadTimeout, httpx.ConnectError) as exc:
                last_exc = exc
                if attempt >= max_attempts - 1:
                    raise
                delay = retry_delay_seconds if retry_delay_seconds is not None else _retry_delay_seconds(attempt)
                await asyncio.sleep(delay)

        if last_exc:
            raise last_exc

        raise RuntimeError("Unexpected fetch_json state.")