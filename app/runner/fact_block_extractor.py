from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag


URL_FIELD_NAMES = {"url", "link", "source_url", "website"}
NAME_FIELD_NAMES = {"name", "title", "product_name", "company_name"}
PRICE_FIELD_NAMES = {"price", "amount", "cost"}
DETAIL_FIELD_NAMES = {
    "description",
    "content",
    "body",
    "text",
    "details",
    "specifications",
    "specs",
    "bio",
    "about",
    "full_description",
}
EMAIL_FIELD_NAMES = {"email", "contact_email"}
PHONE_FIELD_NAMES = {"phone", "contact_phone", "mobile"}
LOCATION_FIELD_NAMES = {"location", "city", "address"}
CATEGORY_FIELD_NAMES = {"category", "type", "industry"}

PRICE_RE = re.compile(r"[$€£¥]\s?\d[\d\s,.\u00A0]*|\d[\d\s,.\u00A0]*\s?(usd|eur|gbp|uah|грн)", re.I)
EMAIL_RE = re.compile(r"[\w.\-+]+@[\w.\-]+\.\w+")
PHONE_RE = re.compile(r"\+?\d[\d\s().-]{6,}\d")

HEADING_SELECTORS = [
    "h1",
    "h2",
    "h3",
    "h4",
    ".title",
    ".name",
    "[class*=title]",
    "[class*=name]",
    "strong",
]


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    text = re.sub(r"\s+", " ", str(value)).strip()
    return text or None


def _safe_select(node: Tag | BeautifulSoup, selector: str) -> list[Tag]:
    try:
        return list(node.select(selector))
    except Exception:
        return []


def _safe_select_one(node: Tag | BeautifulSoup, selector: str) -> Tag | None:
    try:
        return node.select_one(selector)
    except Exception:
        return None


def _candidate_key(tag: Tag) -> str:
    classes = sorted(tag.get("class", []))[:4]
    class_key = ".".join(classes) if classes else ""
    child_tags = [child.name for child in tag.find_all(recursive=False) if isinstance(child, Tag)]
    child_key = ",".join(child_tags[:4])
    return f"{tag.name}|{class_key}|{child_key}"


def _text_len(tag: Tag) -> int:
    return len(_clean_text(tag.get_text(" ", strip=True)) or "")


def _leaf_like_fact_nodes(node: Tag) -> list[Tag]:
    result: list[Tag] = []

    for item in node.find_all(["p", "div", "li", "span"], recursive=True):
        direct_blocks = [
            child for child in item.find_all(recursive=False)
            if isinstance(child, Tag) and child.name in {"div", "p", "li"}
        ]
        if direct_blocks:
            continue

        text = _clean_text(item.get_text(" ", strip=True))
        if not text or len(text) < 3:
            continue
        if len(text) > 220:
            continue

        result.append(item)

    return result


def _extract_heading(node: Tag) -> str | None:
    for selector in HEADING_SELECTORS:
        found = _safe_select_one(node, selector)
        if not found:
            continue
        text = _clean_text(found.get_text(" ", strip=True))
        if text and 2 <= len(text) <= 160:
            return text

    direct_text = _clean_text(node.get_text(" ", strip=True))
    if direct_text and 3 <= len(direct_text) <= 120:
        return direct_text

    return None


def _extract_fact_pairs(node: Tag) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    for item in _leaf_like_fact_nodes(node):
        strong = item.find(["strong", "b"])
        if strong:
            label = _clean_text(strong.get_text(" ", strip=True))
            full = _clean_text(item.get_text(" ", strip=True))
            if label and full and len(full) > len(label):
                tail = full[len(label):].strip(" :|-")
                if tail:
                    pair = (label.lower(), tail)
                    if pair not in seen:
                        seen.add(pair)
                        pairs.append(pair)
                    continue

        text = _clean_text(item.get_text(" ", strip=True))
        if not text:
            continue

        match = re.match(r"^\s*([A-Za-z][A-Za-z0-9 /&()\-]{1,40})\s*:\s*(.+?)\s*$", text)
        if not match:
            continue

        label = _clean_text(match.group(1))
        value = _clean_text(match.group(2))
        if not label or not value:
            continue

        pair = (label.lower(), value)
        if pair not in seen:
            seen.add(pair)
            pairs.append(pair)

    return pairs


def _best_href(node: Tag, page_url: str) -> str | None:
    links = _safe_select(node, "a[href]")
    ranked: list[str] = []

    for link in links:
        href = _clean_text(link.get("href"))
        if not href:
            continue

        href_lower = href.lower()
        if href_lower.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue

        ranked.append(urljoin(page_url, href))

    return ranked[0] if ranked else None


def _build_description_from_pairs(pairs: list[tuple[str, str]], node: Tag, heading: str | None) -> str | None:
    if pairs:
        parts = [f"{label.title()}: {value}" for label, value in pairs[:8]]
        return _clean_text(" | ".join(parts))

    full = _clean_text(node.get_text(" ", strip=True)) or ""
    if heading and full.lower().startswith(heading.lower()):
        tail = full[len(heading):].strip(" :|-")
        if tail:
            return _clean_text(tail[:500])

    return _clean_text(full[:500]) if len(full) > 40 else None


def _lookup_pair_value(
    pairs: list[tuple[str, str]],
    keywords: tuple[str, ...],
) -> str | None:
    for label, value in pairs:
        if any(keyword in label for keyword in keywords):
            return value
    return None


class RepeatedFactBlockExtractor:
    """
    Universal extractor for pages shaped like:
    repeated block = title/heading + labeled facts
    Example class of pages:
    - country cards with capital / population / area
    - profile blocks with role / company / city
    - stat blocks with label:value lines
    """

    def _group_candidates(self, soup: BeautifulSoup) -> list[list[Tag]]:
        groups_ranked: list[tuple[float, list[Tag]]] = []

        for parent in soup.find_all(["main", "section", "div", "ul", "ol", "body"]):
            children = [child for child in parent.find_all(recursive=False) if isinstance(child, Tag)]
            if len(children) < 3:
                continue

            grouped: dict[str, list[Tag]] = {}
            for child in children:
                grouped.setdefault(_candidate_key(child), []).append(child)

            for _, group in grouped.items():
                if len(group) < 3:
                    continue

                headings = 0
                facts = 0
                medium_text = 0

                for item in group[: min(12, len(group))]:
                    heading = _extract_heading(item)
                    pairs = _extract_fact_pairs(item)
                    text_length = _text_len(item)

                    if heading:
                        headings += 1
                    if pairs:
                        facts += 1
                    if 20 <= text_length <= 600:
                        medium_text += 1

                if headings < max(2, len(group) // 2):
                    continue

                score = 0.0
                score += float(headings) * 2.0
                score += float(facts) * 3.0
                score += float(medium_text) * 0.5
                score += float(len(group)) * 0.3

                groups_ranked.append((score, group))

        groups_ranked.sort(key=lambda item: item[0], reverse=True)
        return [group for _, group in groups_ranked]

    def _build_record(self, node: Tag, page_url: str, desired_fields: list[str]) -> dict | None:
        heading = _extract_heading(node)
        pairs = _extract_fact_pairs(node)
        best_url = _best_href(node, page_url)

        if not heading and not pairs:
            return None

        record: dict = {}

        for field in desired_fields:
            lowered = field.lower()
            value: str | None = None

            if lowered in NAME_FIELD_NAMES:
                value = heading

            elif lowered in URL_FIELD_NAMES:
                value = best_url or page_url

            elif lowered in DETAIL_FIELD_NAMES:
                value = _build_description_from_pairs(pairs, node, heading)

            elif lowered in PRICE_FIELD_NAMES:
                value = _lookup_pair_value(pairs, ("price", "cost", "rent", "salary", "amount"))
                if not value:
                    match = PRICE_RE.search(_clean_text(node.get_text(" ", strip=True)) or "")
                    value = _clean_text(match.group(0)) if match else None

            elif lowered in EMAIL_FIELD_NAMES:
                value = _lookup_pair_value(pairs, ("email",))
                if not value:
                    match = EMAIL_RE.search(_clean_text(node.get_text(" ", strip=True)) or "")
                    value = _clean_text(match.group(0)) if match else None

            elif lowered in PHONE_FIELD_NAMES:
                value = _lookup_pair_value(pairs, ("phone", "mobile", "tel"))
                if not value:
                    match = PHONE_RE.search(_clean_text(node.get_text(" ", strip=True)) or "")
                    value = _clean_text(match.group(0)) if match else None

            elif lowered in LOCATION_FIELD_NAMES:
                value = _lookup_pair_value(pairs, ("location", "city", "capital", "address", "region", "state"))

            elif lowered in CATEGORY_FIELD_NAMES:
                value = _lookup_pair_value(pairs, ("category", "type", "industry", "sector"))

            else:
                value = _lookup_pair_value(pairs, (lowered,))

            record[field] = value

        title_present = any(
            record.get(field)
            for field in desired_fields
            if field.lower() in NAME_FIELD_NAMES
        )
        non_empty = sum(1 for field in desired_fields if record.get(field))

        if not title_present or non_empty == 0:
            return None

        record["_detail_url"] = best_url
        record["_source_url"] = page_url
        record["_diagnostic_source"] = "fact_block"
        return record

    def extract(
        self,
        page_url: str,
        html: str,
        desired_fields: list[str],
    ) -> list[dict]:
        soup = BeautifulSoup(html, "lxml")

        for group in self._group_candidates(soup):
            records: list[dict] = []

            for node in group:
                record = self._build_record(node, page_url, desired_fields)
                if record:
                    records.append(record)

            if len(records) >= 3:
                return records

        return []