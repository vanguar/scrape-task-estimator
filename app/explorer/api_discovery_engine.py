from __future__ import annotations

import ssl
import json
import re
from urllib.parse import urljoin, urlparse, parse_qs

import certifi
import httpx
from bs4 import BeautifulSoup

from app.config import settings
from app.explorer.api_discovery_contract import ApiDiscoveryCandidate


FETCH_PATTERNS = [
    r"""fetch\(\s*["']([^"'#]+)["']""",
    r"""axios\.(?:get|post|put|patch)\(\s*["']([^"'#]+)["']""",
    r"""\$\.(?:get|getJSON|post)\(\s*["']([^"'#]+)["']""",
    r"""\$\.ajax\(\s*\{.*?url\s*:\s*["']([^"'#]+)["']""",
    r"""url\s*:\s*["']([^"'#]+)["']""",
    r"""["'](/api/[^"' ]+)["']""",
    r"""["']([^"']+\.json(?:\?[^"']*)?)["']""",
    r"""["']([^"']*graphql[^"']*)["']""",
]

# Более широкий набор для JS bundle:
# тут уже ловим не только /api/*, но и обычные data/listing endpoints.
JS_STRING_PATTERNS = [
    r"""["']((?:/|https?://)[^"' ]*(?:api|graphql|json|quote|quotes|item|items|product|products|result|results|search|list|catalog|feed)[^"' ]*)["']""",
    r"""["']((?:/|https?://)[^"' ]+\?(?:[^"' ]*?(?:page|offset|limit|cursor)=[^"' ]*))["']""",
    r"""["']((?:/|https?://)[^"' ]+\.(?:json)(?:\?[^"' ]*)?)["']""",
]

LIBRARY_JS_HINTS = (
    "jquery",
    "bootstrap",
    "popper",
    "gtm",
    "googletagmanager",
    "google-analytics",
    "analytics",
    "hotjar",
    "clarity",
    "cookie",
    "ads",
    "vendor",
    "polyfill",
)

LIKELY_RECORD_KEYS = {
    "items",
    "results",
    "records",
    "products",
    "posts",
    "data",
    "entries",
    "nodes",
    "edges",
    "quotes",
    "objects",
    "rows",
    "hits",
}


def _same_domain(base_url: str, candidate_url: str) -> bool:
    try:
        return urlparse(base_url).netloc == urlparse(candidate_url).netloc
    except Exception:
        return False


def _is_obvious_antibot_candidate_url(url: str) -> bool:
    lowered = (url or "").lower()
    if not lowered:
        return False

    bad_tokens = (
        "__challenge",
        "challenge.js",
        "/challenge",
        "/cdn-cgi/",
        "captcha",
        "recaptcha",
        "hcaptcha",
        "datadome",
        "perimeterx",
        "px-cdn",
        "/px/",
        "/akam/",
        "akamai",
    )

    return any(token in lowered for token in bad_tokens)


def _normalize_candidate(base_url: str, raw: str) -> str | None:
    if not raw:
        return None

    raw = raw.strip().strip('"').strip("'")
    if not raw:
        return None

    if raw.startswith(("javascript:", "mailto:", "tel:", "data:")):
        return None

    normalized = urljoin(base_url, raw)

    parsed = urlparse(normalized)
    if parsed.scheme not in {"http", "https"}:
        return None

    if not _same_domain(base_url, normalized):
        return None

    if _is_obvious_antibot_candidate_url(normalized):
        return None

    return normalized

def _dedupe_seed_pairs(items: list[tuple[str, str]]) -> list[tuple[str, str]]:
    source_priority = {
        "script_pattern": 5,
        "embedded_payload": 4,
        "heuristic_guess": 3,
        "dom_link": 2,
        "js_bundle": 1,
    }

    best: dict[str, str] = {}

    for url, source in items:
        existing = best.get(url)
        if existing is None:
            best[url] = source
            continue

        if source_priority.get(source, 0) > source_priority.get(existing, 0):
            best[url] = source

    return list(best.items())


def _is_probable_library_js(url: str) -> bool:
    lowered = (url or "").lower()
    return any(token in lowered for token in LIBRARY_JS_HINTS)


def _guess_common_api_candidates(base_url: str, html: str) -> list[tuple[str, str]]:
    parsed = urlparse(base_url)
    root = f"{parsed.scheme}://{parsed.netloc}"

    soup = BeautifulSoup(html, "lxml")
    title_text = soup.title.get_text(" ", strip=True).lower() if soup.title else ""
    body_text = soup.get_text(" ", strip=True).lower()[:3000]

    entity_tokens: set[str] = set()

    for part in parsed.path.split("/"):
        token = part.strip().lower()
        token = re.sub(r"[^a-z0-9_\-]", "", token)
        if len(token) >= 4 and token not in {"page", "pages", "scroll", "ajax", "json", "api"}:
            entity_tokens.add(token.rstrip("s"))

    for token in (
        "quote", "quotes",
        "product", "products",
        "item", "items",
        "job", "jobs",
        "post", "posts",
        "result", "results",
        "user", "users",
    ):
        if token in title_text or token in body_text:
            entity_tokens.add(token.rstrip("s"))

    found: list[tuple[str, str]] = []

    for token in sorted(entity_tokens):
        guesses = [
            f"{root}/api/{token}?page=1",
            f"{root}/api/{token}s?page=1",
            f"{root}/api/{token}",
            f"{root}/api/{token}s",
            f"{root}/api/{token}.json",
            f"{root}/api/{token}s.json",
            f"{root}/{token}.json",
            f"{root}/{token}s.json",
        ]

        for guess in guesses:
            normalized = _normalize_candidate(base_url, guess)
            if normalized:
                found.append((normalized, "heuristic_guess"))

    return _dedupe_seed_pairs(found)

def _extract_script_candidates(base_url: str, html: str) -> list[tuple[str, str]]:
    soup = BeautifulSoup(html, "lxml")
    found: list[tuple[str, str]] = []

    # Сначала inline <script>...</script>
    for script in soup.find_all("script"):
        script_text = script.string or script.get_text(" ", strip=False) or ""
        if not script_text:
            continue

        for raw in _iter_js_candidate_strings(script_text):
            normalized = _normalize_candidate(base_url, raw)
            if normalized:
                found.append((normalized, "script_pattern"))

    # Потом fallback по всему HTML
    for raw in _iter_js_candidate_strings(html):
        normalized = _normalize_candidate(base_url, raw)
        if normalized:
            found.append((normalized, "script_pattern"))

    return _dedupe_seed_pairs(found)


def _extract_embedded_payload_candidates(base_url: str, html: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []

    patterns = [
        r"__NEXT_DATA__\s*=\s*({.*?})",
        r"__NUXT__\s*=\s*({.*?})",
        r"window\.__INITIAL_STATE__\s*=\s*({.*?})",
        r"window\.__PRELOADED_STATE__\s*=\s*({.*?})",
    ]

    def walk(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                yield k, v
                yield from walk(v)
        elif isinstance(obj, list):
            for item in obj:
                yield from walk(item)

    for pattern in patterns:
        for match in re.finditer(pattern, html, re.I | re.S):
            try:
                payload = json.loads(match.group(1))
            except Exception:
                continue

            for _, value in walk(payload):
                if isinstance(value, str):
                    if "api" in value or value.endswith(".json"):
                        normalized = _normalize_candidate(base_url, value)
                        if normalized:
                            found.append((normalized, "embedded_payload"))

    return found


def _extract_dom_candidates(base_url: str, html: str) -> list[tuple[str, str]]:
    soup = BeautifulSoup(html, "lxml")
    found: list[tuple[str, str]] = []

    for tag in soup.select("link[href], a[href], script[src]"):
        href = tag.get("href") or tag.get("src")
        if not href:
            continue

        normalized = _normalize_candidate(base_url, href)
        if not normalized:
            continue

        lowered = normalized.lower()

        if "/api/" in lowered or "graphql" in lowered or lowered.endswith(".json"):
            found.append((normalized, "dom_link"))

        if lowered.endswith(".js") and not _is_probable_library_js(lowered):
            found.append((normalized, "js_bundle"))

    return _dedupe_seed_pairs(found)


def _rank_seed_candidate(url: str, source: str) -> float:
    lowered = url.lower()
    score = 0.0

    if "/api/" in lowered:
        score += 5
    if "graphql" in lowered:
        score += 4
    if lowered.endswith(".json"):
        score += 4
    if "quote" in lowered:
        score += 3
    if any(token in lowered for token in ("page=", "offset=", "limit=", "cursor=")):
        score += 2
    if source == "embedded_payload":
        score += 2
    if source == "heuristic_guess":
        score += 1.5
    if source == "js_bundle":
        score += 0.5
    if source == "js_extracted":
        score += 3

    return score


def _extract_sample_keys(payload) -> list[str]:
    if isinstance(payload, list) and payload and isinstance(payload[0], dict):
        return list(payload[0].keys())[:20]

    if isinstance(payload, dict):
        for key in LIKELY_RECORD_KEYS:
            value = payload.get(key)
            if isinstance(value, list) and value and isinstance(value[0], dict):
                return list(value[0].keys())[:20]
        return list(payload.keys())[:20]

    return []


def _looks_like_records_api(payload) -> bool:
    if isinstance(payload, list):
        return isinstance(payload[0], dict) if payload else False

    if isinstance(payload, dict):
        for key in LIKELY_RECORD_KEYS:
            if key in payload and isinstance(payload[key], list):
                return True

    return False


def _collect_pagination_hints(url: str, payload) -> list[str]:
    hints: list[str] = []

    try:
        query = parse_qs(urlparse(url).query)
        for key in ("page", "pages", "offset", "limit", "cursor"):
            if key in query:
                hints.append(key)
    except Exception:
        pass

    PAGINATION_KEYS = (
        "page",
        "pages",
        "offset",
        "limit",
        "cursor",
        "has_next",
        "hasPrevious",
        "hasNext",
        "next",
        "prev",
        "total_pages",
        "totalPages",
        "next_page",
        "prev_page",
        "previous_page",
        "nextPage",
        "prevPage",
        "current_page",
        "currentPage",
        "per_page",
        "perPage",
        "has_more",
        "hasMore",
        "after",
        "before",
        "startCursor",
        "endCursor",
    )

    def walk(node, depth: int = 0) -> None:
        if not isinstance(node, dict):
            return

        if depth > 3:
            return

        for key, value in node.items():
            if key in PAGINATION_KEYS:
                hints.append(key)

            if isinstance(value, dict):
                walk(value, depth + 1)

    if isinstance(payload, dict):
        walk(payload, depth=0)

    return list(dict.fromkeys(hints))


def _iter_js_candidate_strings(js_text: str) -> list[str]:
    found: list[str] = []

    for pattern in FETCH_PATTERNS:
        for match in re.finditer(pattern, js_text, re.I | re.S):
            value = match.group(1).strip()
            if value:
                found.append(value)

    for pattern in JS_STRING_PATTERNS:
        for match in re.finditer(pattern, js_text, re.I | re.S):
            value = match.group(1).strip()
            if value:
                found.append(value)

    return list(dict.fromkeys(found))

def _sort_seed_pairs(items: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return sorted(
        items,
        key=lambda x: _rank_seed_candidate(x[0], x[1]),
        reverse=True,
    )


def _prune_noisy_results(results: list[ApiDiscoveryCandidate]) -> list[ApiDiscoveryCandidate]:
    cleaned: list[ApiDiscoveryCandidate] = []

    for item in results:
        if _is_obvious_antibot_candidate_url(item.url):
            continue

        noisy_js_bundle = (
            item.source == "js_bundle"
            and not item.looks_like_json
            and not item.looks_like_records_api
            and any(note == "js_scanned_no_api" for note in item.notes)
        )
        if noisy_js_bundle:
            continue

        cleaned.append(item)

    has_strong_records_api = any(item.looks_like_records_api for item in cleaned)
    if not has_strong_records_api:
        return cleaned

    strict: list[ApiDiscoveryCandidate] = []
    for item in cleaned:
        if item.looks_like_records_api:
            strict.append(item)
            continue

        if item.looks_like_json:
            strict.append(item)
            continue

        if item.source == "heuristic_guess":
            continue

        strict.append(item)

    return strict


async def _extract_api_from_js(page_url: str, js_url: str, client: httpx.AsyncClient) -> list[str]:
    try:
        response = await client.get(js_url)
        if response.status_code >= 400:
            return []

        text = response.text[:400000]
        raw_candidates = _iter_js_candidate_strings(text)

        found: list[str] = []
        for raw in raw_candidates:
            normalized = _normalize_candidate(page_url, raw)
            if normalized:
                found.append(normalized)

        return list(dict.fromkeys(found))

    except Exception:
        return []


async def _probe_candidate(
    url: str,
    source: str,
    base_score: float,
    *,
    page_url: str | None = None,
) -> ApiDiscoveryCandidate:
    headers = {
        "User-Agent": settings.user_agent,
        "Accept": "application/json,text/plain,*/*",
    }

    candidate = ApiDiscoveryCandidate(url=url, source=source, score=base_score)

    try:
        ssl_context = ssl.create_default_context(cafile=certifi.where())

        async with httpx.AsyncClient(
            timeout=10,
            headers=headers,
            verify=ssl_context,
            follow_redirects=True,
        ) as client:
            if source == "js_bundle":
                if _is_obvious_antibot_candidate_url(url):
                    candidate.notes.append("skipped_antibot_bundle")
                    candidate.score -= 10
                    return candidate

                js_apis = await _extract_api_from_js(page_url or url, url, client)

                candidate.notes.append(f"js_bundle_probe_found={len(js_apis)}")

                best_candidate = None

                for api_url in js_apis[:8]:
                    if _is_obvious_antibot_candidate_url(api_url):
                        continue

                    sub = await _probe_candidate(
                        api_url,
                        "js_extracted",
                        _rank_seed_candidate(api_url, "js_extracted"),
                        page_url=page_url or url,
                    )

                    if sub.looks_like_records_api:
                        sub.notes.append(f"promoted_from_js_bundle={url}")
                        return sub

                    if sub.looks_like_json:
                        if not best_candidate or sub.score > best_candidate.score:
                            best_candidate = sub

                if best_candidate:
                    best_candidate.notes.append(f"best_from_js_bundle={url}")
                    return best_candidate

                candidate.notes.append("js_scanned_no_api")
                candidate.score -= 4
                return candidate

            response = await client.get(url)

        candidate.status_code = response.status_code
        candidate.content_type = response.headers.get("content-type", "")

        if response.status_code >= 400:
            candidate.score -= 5
            candidate.notes.append(f"http_{response.status_code}")
            return candidate

        text = response.text[:400000]
        lowered_content_type = (candidate.content_type or "").lower()

        if "json" in lowered_content_type:
            payload = response.json()

            candidate.looks_like_json = True
            candidate.sample_keys = _extract_sample_keys(payload)
            candidate.looks_like_records_api = _looks_like_records_api(payload)
            candidate.pagination_hints = _collect_pagination_hints(url, payload)

            candidate.score += 6
            if candidate.looks_like_records_api:
                candidate.score += 10
            if candidate.sample_keys:
                candidate.score += min(len(candidate.sample_keys), 5)

            if isinstance(payload, dict):
                for key in LIKELY_RECORD_KEYS:
                    value = payload.get(key)
                    if isinstance(value, list):
                        candidate.notes.append(f"records_key={key}")
                        break

        else:
            stripped = text.strip()
            if stripped.startswith("{") or stripped.startswith("["):
                try:
                    payload = json.loads(stripped)
                    candidate.looks_like_json = True
                    candidate.sample_keys = _extract_sample_keys(payload)
                    candidate.looks_like_records_api = _looks_like_records_api(payload)
                    candidate.pagination_hints = _collect_pagination_hints(url, payload)

                    candidate.score += 4
                    if candidate.looks_like_records_api:
                        candidate.score += 8
                except Exception:
                    candidate.notes.append("json_like_text_parse_failed")
            else:
                candidate.notes.append("non_json_response")

    except Exception as e:
        candidate.notes.append(str(type(e).__name__))
        candidate.score -= 6

    return candidate


async def discover_api_candidates(base_url: str, html: str, limit: int = 8) -> list[ApiDiscoveryCandidate]:
    raw: list[tuple[str, str]] = []
    raw += _extract_script_candidates(base_url, html)
    raw += _extract_embedded_payload_candidates(base_url, html)
    raw += _extract_dom_candidates(base_url, html)
    raw += _guess_common_api_candidates(base_url, html)

    dedup = _dedupe_seed_pairs(raw)
    ranked = _sort_seed_pairs(dedup)

    explicit_seeds = [item for item in ranked if item[1] != "heuristic_guess"]
    heuristic_seeds = [item for item in ranked if item[1] == "heuristic_guess"]

    results: list[ApiDiscoveryCandidate] = []

    for url, source in explicit_seeds[:limit]:
        score = _rank_seed_candidate(url, source)
        result = await _probe_candidate(url, source, score, page_url=base_url)
        results.append(result)

    if not any(item.looks_like_records_api for item in results):
        remaining_slots = max(0, limit - len(results))
        heuristic_budget = remaining_slots if not explicit_seeds else min(max(remaining_slots, 0), 3)
        if heuristic_budget == 0 and not explicit_seeds:
            heuristic_budget = limit

        for url, source in heuristic_seeds[:heuristic_budget]:
            score = _rank_seed_candidate(url, source)
            result = await _probe_candidate(url, source, score, page_url=base_url)
            results.append(result)

    results = _prune_noisy_results(results)
    results.sort(
        key=lambda x: (
            x.looks_like_records_api,
            x.looks_like_json,
            x.score,
            len(x.sample_keys),
        ),
        reverse=True,
    )

    return results[:limit]