from __future__ import annotations
import ssl
import asyncio
import re
from urllib.parse import urljoin, urlparse

import certifi
import httpx
from bs4 import BeautifulSoup

from app.config import settings
from app.runner.http_client import _choose_user_agent, _retry_delay_seconds, _retry_statuses
from app.schemas import TargetProbeResult



PAGINATION_PATTERNS = [
    r"\bnext\b",
    r"\bprevious\b",
    r"\bpage=\d+",
    r"\bpagination\b",
    r"\bpages\b",
]

API_PATTERNS = [
    r"/api/",
    r"graphql",
    r"application/json",
    r"__NEXT_DATA__",
]

ANTIBOT_PATTERNS = [
    # Cloudflare
    r"cloudflare",
    r"cf-browser-verification",
    r"just a moment",
    r"checking your browser",
    # AWS WAF / Amazon bot detection
    r"awswafcookiedomainlist",
    r"gokuprops",
    r"window\.awswaf",
    r"aws-waf-token",
    # Generic challenge / block pages
    r"attention required",
    r"captcha",
    r"verify you are human",
    r"are you a robot",
    r"access denied",
    r"temporarily blocked",
    r"robot check",
    r"unusual traffic",
    r"ddos-guard",
    r"sucuri website firewall",
    r"incapsula incident",
    r"distilnetworks",
    r"px-captcha",
    r"perimeterx",
]

def detect_antibot_challenge(html: str) -> str | None:
    """Return a short label if *html* looks like a bot-challenge page, else None."""
    lowered = html.lower()
    # Check specific markers first for a more precise label.
    specific: list[tuple[str, str]] = [
        ("awswafcookiedomainlist", "aws_waf"),
        ("gokuprops", "amazon_bot_check"),
        ("window.awswaf", "aws_waf"),
        ("aws-waf-token", "aws_waf"),
        ("cf-browser-verification", "cloudflare"),
        ("just a moment", "cloudflare"),
        ("checking your browser", "cloudflare"),
        ("px-captcha", "perimeterx"),
        ("perimeterx", "perimeterx"),
        ("incapsula incident", "incapsula"),
        ("ddos-guard", "ddos_guard"),
        ("sucuri website firewall", "sucuri"),
        ("distilnetworks", "distil"),
        ("captcha", "captcha"),
        ("verify you are human", "captcha"),
        ("are you a robot", "captcha"),
        ("robot check", "robot_check"),
        ("access denied", "access_denied"),
        ("temporarily blocked", "blocked"),
    ]
    for marker, label in specific:
        if marker in lowered:
            return label
    return None


LISTING_PATTERNS = [
    r"\bproducts?\b",
    r"\bitems?\b",
    r"\bcatalog\b",
    r"\blistings?\b",
    r"\bresults\b",
    r"\bquotes\b",
    r"\bbooks\b",
]

DETAIL_PATTERNS = [
    r"\bproduct\b",
    r"\bdetail\b",
    r"\bitem\b",
    r"\bprofile\b",
    r"\bquote\b",
    r"\bbook\b",
]


def _contains_any(text: str, patterns: list[str]) -> bool:
    lowered = text.lower()
    return any(re.search(pattern, lowered) for pattern in patterns)


def _same_domain(base_url: str, candidate_url: str) -> bool:
    try:
        return urlparse(base_url).netloc == urlparse(candidate_url).netloc
    except Exception:
        return False


def _is_internal_href(base_url: str, href: str) -> bool:
    if not href:
        return False

    href = href.strip()
    if href.startswith("#") or href.startswith("javascript:") or href.startswith("mailto:") or href.startswith("tel:"):
        return False

    if href.startswith("/"):
        return True

    if href.startswith("http"):
        return _same_domain(base_url, href)

    return True


def _normalize_internal_href(base_url: str, href: str) -> str:
    return urljoin(base_url, href.strip())

def _is_noise_navigation_href(href: str) -> bool:
    lowered = (href or "").strip().lower()
    if not lowered:
        return True

    noise_tokens = (
        "/page/",
        "?page=",
        "&page=",
        "?p=",
        "&p=",
        "/tag/",
        "/tags/",
        "/author/",
        "/authors/",
        "/category/",
        "/categories/",
        "/filter/",
        "?sort=",
        "&sort=",
        "?view=",
        "&view=",
    )
    return any(token in lowered for token in noise_tokens)


def _is_probable_detail_like_href(href: str) -> bool:
    lowered = (href or "").strip().lower()
    if not lowered:
        return False

    if _is_noise_navigation_href(lowered):
        return False

    if re.search(r"/\d+/?$", lowered):
        return True

    strong_tokens = (
        "/product/",
        "/item/",
        "/detail/",
        "/profile/",
        "/job/",
        "/vacancy/",
        "/quote/",
        "/book/",
        "/catalogue/",
    )
    return any(token in lowered for token in strong_tokens)


def _is_probable_listing_path(url: str) -> bool:
    lowered = (url or "").strip().lower()
    if not lowered:
        return False

    listing_tokens = (
        "/products",
        "/items",
        "/results",
        "/search",
        "/catalog",
        "/catalogue",
        "/list",
        "/collections",
        "/jobs",
        "/vacancies",
        "/quotes",
    )
    return any(token in lowered for token in listing_tokens)


async def probe_url(url: str) -> TargetProbeResult:
    headers = {
        "User-Agent": _choose_user_agent(),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    try:
        ssl_context = ssl.create_default_context(cafile=certifi.where())

        async with httpx.AsyncClient(
            timeout=settings.request_timeout,
            headers=headers,
            follow_redirects=True,
            verify=ssl_context,
        ) as client:
            response = None
            retry_statuses = _retry_statuses()

            for attempt in range(settings.http_retry_max_attempts):
                response = await client.get(url)

                if response.status_code not in retry_statuses:
                    break

                if attempt >= settings.http_retry_max_attempts - 1:
                    break

                delay = _retry_delay_seconds(
                    attempt,
                    response.headers.get("Retry-After"),
                )
                await asyncio.sleep(delay)

        content_type = response.headers.get("content-type", "")
        text = response.text[:500000]
        is_html = "html" in content_type.lower()

        soup = BeautifulSoup(text, "lxml") if is_html else None
        title = None

        if soup and soup.title and soup.title.string:
            title = soup.title.string.strip()

        signal_blob = " ".join(
            [
                response.text[:100000],
                content_type,
                title or "",
            ]
        )

        has_pagination_hint = _contains_any(signal_blob, PAGINATION_PATTERNS)
        has_api_hint = _contains_any(signal_blob, API_PATTERNS)
        anti_bot_hint = _contains_any(signal_blob, ANTIBOT_PATTERNS)

        has_table_hint = False
        is_probably_js_heavy = False
        has_login_hint = False
        has_login_form_hint = False
        has_listing_hint = False
        has_detail_page_hint = False
        item_link_count = 0
        internal_link_count = 0
        form_count = 0
        script_count = 0

        if soup:
            has_table_hint = soup.find("table") is not None

            forms = soup.find_all("form")
            scripts = soup.find_all("script")
            links = soup.find_all("a", href=True)

            password_inputs = soup.find_all("input", {"type": "password"})

            form_count = len(forms)
            script_count = len(scripts)

            app_root_markers = [
                "__NEXT_DATA__",
                "id=\"__next\"",
                "id=\"root\"",
                "ng-version",
                "webpack",
                "hydration",
            ]
            app_root_blob = response.text[:100000]
            js_marker_hits = sum(marker.lower() in app_root_blob.lower() for marker in app_root_markers)

            body_text_len = len(soup.get_text(" ", strip=True))
            is_probably_js_heavy = js_marker_hits >= 1 or (body_text_len < 800 and script_count >= 8)

            internal_links: list[str] = []
            detail_like_links: list[str] = []

            for link in links:
                href = link.get("href", "").strip()
                if not _is_internal_href(str(response.url), href):
                    continue

                normalized = _normalize_internal_href(str(response.url), href)
                internal_links.append(normalized)

                if _is_probable_detail_like_href(normalized):
                    detail_like_links.append(normalized)

            unique_internal_links = list(dict.fromkeys(internal_links))
            unique_detail_like_links = list(dict.fromkeys(detail_like_links))

            internal_link_count = len(unique_internal_links)
            item_link_count = len(unique_detail_like_links)

            listing_path_hint = _is_probable_listing_path(str(response.url))

            has_listing_hint = (
                listing_path_hint
                or _contains_any(signal_blob, LISTING_PATTERNS)
                or (item_link_count >= 5 and internal_link_count >= 10)
                or (has_pagination_hint and item_link_count >= 3)
            )

            has_detail_page_hint = (
                item_link_count >= 2
                or (_contains_any(signal_blob, DETAIL_PATTERNS) and item_link_count >= 1)
            )

            login_form_like = False
            for form in forms:
                form_text = form.get_text(" ", strip=True).lower()
                form_action = (form.get("action") or "").lower()
                if any(word in form_text for word in ["login", "log in", "sign in", "password", "username", "email"]):
                    login_form_like = True
                    break
                if any(word in form_action for word in ["login", "signin", "sign-in", "auth"]):
                    login_form_like = True
                    break

            has_login_form_hint = len(password_inputs) > 0 or login_form_like

            page_text_lower = soup.get_text(" ", strip=True).lower()
            explicit_login_wall_markers = [
                "please log in",
                "please login",
                "sign in to continue",
                "log in to continue",
                "members only",
                "access restricted",
            ]
            has_login_wall_text = any(marker in page_text_lower for marker in explicit_login_wall_markers)

            has_login_hint = has_login_form_hint or has_login_wall_text

        detected_signals: list[str] = []

        if is_html:
            detected_signals.append("html_response")
        if is_probably_js_heavy:
            detected_signals.append("js_heavy")
        if has_pagination_hint:
            detected_signals.append("pagination_hint")
        if has_login_hint:
            detected_signals.append("login_hint")
        if has_login_form_hint:
            detected_signals.append("login_form_hint")
        if has_api_hint:
            detected_signals.append("api_hint")
        if has_table_hint:
            detected_signals.append("table_hint")
        if has_listing_hint:
            detected_signals.append("listing_hint")
        if has_detail_page_hint:
            detected_signals.append("detail_page_hint")
        if anti_bot_hint:
            detected_signals.append("anti_bot_hint")
        if response.status_code in (401, 403, 429):
            detected_signals.append(f"http_{response.status_code}")

        return TargetProbeResult(
            url=url,
            final_url=str(response.url),
            status_code=response.status_code,
            content_type=content_type,
            title=title,
            is_html=is_html,
            is_probably_js_heavy=is_probably_js_heavy,
            has_pagination_hint=has_pagination_hint,
            has_login_hint=has_login_hint,
            has_login_form_hint=has_login_form_hint,
            has_api_hint=has_api_hint,
            has_table_hint=has_table_hint,
            has_listing_hint=has_listing_hint,
            has_detail_page_hint=has_detail_page_hint,
            anti_bot_hint=anti_bot_hint,
            item_link_count=item_link_count,
            internal_link_count=internal_link_count,
            form_count=form_count,
            script_count=script_count,
            detected_signals=detected_signals,
        )

    except Exception as exc:
        return TargetProbeResult(
            url=url,
            error=str(exc),
            detected_signals=["probe_error"],
        )