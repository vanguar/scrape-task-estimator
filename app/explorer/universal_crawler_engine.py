from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup


@dataclass
class UniversalPageAnalysis:
    url: str
    title: str | None = None
    listing_links: list[str] = field(default_factory=list)
    pagination_links: list[str] = field(default_factory=list)
    detail_like_links: list[str] = field(default_factory=list)
    json_ld_blocks: int = 0
    tables_found: int = 0
    forms_found: int = 0
    scripts_found: int = 0
    text_length: int = 0


def _same_domain(base_url: str, candidate_url: str) -> bool:
    try:
        return urlparse(base_url).netloc == urlparse(candidate_url).netloc
    except Exception:
        return False


def _normalize_link(base_url: str, href: str) -> str | None:
    if not href:
        return None

    href = href.strip()
    if not href or href.startswith("#"):
        return None
    if href.startswith("javascript:") or href.startswith("mailto:") or href.startswith("tel:"):
        return None

    normalized = urljoin(base_url, href)
    if not _same_domain(base_url, normalized):
        return None

    return normalized


def _looks_like_pagination(href: str, text: str) -> bool:
    blob = f"{href} {text}".lower()
    patterns = [
        r"\bnext\b",
        r"\bprev\b",
        r"\bprevious\b",
        r"\bpage\b",
        r"page=\d+",
        r"/page/\d+",
    ]
    return any(re.search(pattern, blob) for pattern in patterns)


def _looks_like_detail_link(href: str) -> bool:
    href = href.lower()

    if re.search(r"/\d+/?$", href):
        return True

    keywords = [
        "product",
        "item",
        "detail",
        "profile",
        "listing",
        "job",
        "vacancy",
        "company",
        "catalogue",
        "quote",
        "book",
    ]
    return any(word in href for word in keywords)


def analyze_html_structure(base_url: str, html: str) -> UniversalPageAnalysis:
    soup = BeautifulSoup(html, "lxml")

    title = soup.title.string.strip() if soup.title and soup.title.string else None
    links = soup.find_all("a", href=True)

    normalized_links: list[str] = []
    pagination_links: list[str] = []
    detail_links: list[str] = []

    for link in links:
        href = link.get("href", "")
        text = link.get_text(" ", strip=True)
        normalized = _normalize_link(base_url, href)
        if not normalized:
            continue

        normalized_links.append(normalized)

        if _looks_like_pagination(normalized, text):
            pagination_links.append(normalized)

        if _looks_like_detail_link(normalized):
            detail_links.append(normalized)

    unique_links = list(dict.fromkeys(normalized_links))
    unique_pagination = list(dict.fromkeys(pagination_links))
    unique_detail = list(dict.fromkeys(detail_links))

    listing_candidates: list[str] = []
    for href in unique_links:
        href_lower = href.lower()
        if any(token in href_lower for token in ["/category", "/catalog", "/list", "/listing", "/products", "/jobs"]):
            listing_candidates.append(href)

    json_ld_blocks = len(soup.find_all("script", {"type": "application/ld+json"}))
    tables_found = len(soup.find_all("table"))
    forms_found = len(soup.find_all("form"))
    scripts_found = len(soup.find_all("script"))
    text_length = len(soup.get_text(" ", strip=True))

    return UniversalPageAnalysis(
        url=base_url,
        title=title,
        listing_links=list(dict.fromkeys(listing_candidates)),
        pagination_links=unique_pagination,
        detail_like_links=unique_detail,
        json_ld_blocks=json_ld_blocks,
        tables_found=tables_found,
        forms_found=forms_found,
        scripts_found=scripts_found,
        text_length=text_length,
    )