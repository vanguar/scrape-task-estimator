from __future__ import annotations

import json
import re
from urllib.parse import urljoin
from bs4 import BeautifulSoup

from app.schemas_builder import DetailSelectorPlan, SelectorCandidate


DETAIL_LIKE_FIELDS = {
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
PHONE_LIKE_FIELDS = {"phone", "contact_phone", "mobile"}
EMAIL_LIKE_FIELDS = {"email", "contact_email"}
URL_LIKE_FIELDS = {"url", "link", "source_url", "website"}
NAME_LIKE_FIELDS = {"name", "title", "product_name", "company_name"}
PRICE_LIKE_FIELDS = {"price", "amount", "cost"}
LOCATION_LIKE_FIELDS = {"location", "city", "address"}
CATEGORY_LIKE_FIELDS = {"category", "type", "industry"}

PRICE_RE = re.compile(r"[$€£¥]\s?\d[\d\s,.\u00A0]*|\d[\d\s,.\u00A0]*\s?(usd|eur|gbp|uah|грн)", re.I)


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    text = re.sub(r"\s+", " ", value).strip()
    return text or None


def _safe_select_one(soup: BeautifulSoup, selector: str):
    try:
        return soup.select_one(selector)
    except Exception:
        return None


def _extract_by_candidate(soup: BeautifulSoup, candidate: SelectorCandidate) -> str | None:
    if candidate.kind != "css":
        return None

    found = _safe_select_one(soup, candidate.value)
    if not found:
        return None

    if candidate.target == "attr" and candidate.attr:
        raw = found.get(candidate.attr)
        if raw is None:
            return None
        return _clean_text(str(raw))

    if candidate.target == "html":
        return _clean_text(str(found))

    return _clean_text(found.get_text(" ", strip=True))


def _extract_json_ld_payloads(soup: BeautifulSoup) -> list[dict]:
    payloads: list[dict] = []

    for script in soup.select('script[type="application/ld+json"]'):
        raw = (script.string or script.get_text() or "").strip()
        if not raw:
            continue
        try:
            parsed = json.loads(raw)
        except Exception:
            continue

        if isinstance(parsed, dict) and isinstance(parsed.get("@graph"), list):
            payloads.extend([item for item in parsed["@graph"] if isinstance(item, dict)])
        elif isinstance(parsed, dict):
            payloads.append(parsed)
        elif isinstance(parsed, list):
            payloads.extend([item for item in parsed if isinstance(item, dict)])

    return payloads


def _looks_like_bad_description(text: str | None, record: dict) -> bool:
    text = _clean_text(text)
    if not text:
        return True

    lowered = text.lower()

    bad_markers = [
        "in stock",
        "add to basket",
        "out of stock",
        "learn apply",
        "apply now",
        "learn more",
        "read more",
        "show more",
        "view details",
        "click here",
    ]
    if any(marker in lowered for marker in bad_markers):
        return True

    if len(text) < 40:
        return True

    title_candidates = [
        record.get("title"),
        record.get("name"),
        record.get("product_name"),
        record.get("company_name"),
    ]
    title_candidates = [str(x).strip().lower() for x in title_candidates if x]

    for title in title_candidates:
        if title and lowered.startswith(title):
            tail = lowered[len(title):].strip(" -–|,:")
            tail_words = tail.split()

            if len(tail) < 40:
                return True

            # Typical bad listing/detail shell:
            # title + company/location/date + CTA, but no real prose.
            if len(tail_words) < 16 and not re.search(r"[.!?;:]", tail):
                return True

    if PRICE_RE.search(text) and len(text) < 120:
        return True

    words = text.split()
    if len(words) < 8:
        return True

    alpha_words = re.findall(r"[A-Za-zА-Яа-яЄєІіЇїҐґ]{2,}", text)
    if len(alpha_words) < 6:
        return True

    unique_alpha_words = {word.lower() for word in alpha_words}
    lexical_diversity = len(unique_alpha_words) / max(len(alpha_words), 1)

    has_iso_date = bool(re.search(r"\b20\d{2}-\d{2}-\d{2}\b", text))
    cta_hits = sum(
        1
        for token in ("learn", "apply", "read more", "learn more", "show more", "view details")
        if token in lowered
    )
    punctuation_hits = len(re.findall(r"[.!?;:]", text))

    # Reject flat label-streams like:
    # "Senior Python Developer Company City 2021-04-08 Learn Apply"
    if has_iso_date and cta_hits > 0 and punctuation_hits == 0:
        return True

    if lexical_diversity < 0.45 and len(words) < 24:
        return True

    return False


def _pick_best_description(*candidates: str | None, record: dict) -> str | None:
    cleaned: list[str] = []
    seen = set()

    for candidate in candidates:
        value = _clean_text(candidate)
        if not value:
            continue
        if value in seen:
            continue
        seen.add(value)
        cleaned.append(value)

    valid = [item for item in cleaned if not _looks_like_bad_description(item, record)]

    if not valid:
        return None

    valid.sort(key=len, reverse=True)
    best = valid[0]
    return _dedupe_repeated_text(best)

def _dedupe_repeated_text(text: str | None) -> str | None:
    text = _clean_text(text)
    if not text:
        return None

    words = text.split()
    if len(words) < 20:
        return text

    half = len(words) // 2
    first = " ".join(words[:half]).strip()
    second = " ".join(words[half:]).strip()

    if first and second:
        second_prefix = second[: max(40, len(first) // 2)].strip()
        if first.startswith(second_prefix) or second.startswith(first[: max(40, len(second) // 2)].strip()):
            shorter = first if len(first) <= len(second) else second
            return _clean_text(shorter)

    # fallback: detect immediate repeated prefix block
    for size in range(min(120, len(words) // 2), 20, -1):
        a = " ".join(words[:size]).strip()
        b = " ".join(words[size:size * 2]).strip()
        if not a or not b:
            continue

        a_norm = re.sub(r"\s+", " ", a).strip().lower()
        b_norm = re.sub(r"\s+", " ", b).strip().lower()

        if a_norm == b_norm:
            return _clean_text(a)

        if a_norm[:80] and (a_norm.startswith(b_norm[:80]) or b_norm.startswith(a_norm[:80])):
            return _clean_text(a if len(a) <= len(b) else b)

    return text


def enrich_record_from_detail_html(
    record: dict,
    html: str,
    desired_fields: list[str],
    selector_plan: DetailSelectorPlan | None = None,
) -> dict:
    soup = BeautifulSoup(html, "lxml")
    json_ld_payloads = _extract_json_ld_payloads(soup)
    body_text = _clean_text(soup.get_text(" ", strip=True)) or ""

    base_url_for_links = (
        record.get("_detail_url")
        or record.get("url")
        or record.get("link")
        or record.get("source_url")
        or record.get("website")
    )
    base_url_for_links = _clean_text(str(base_url_for_links)) if base_url_for_links else None

    selector_values: dict[str, str | None] = {}
    if selector_plan:
        for field_plan in selector_plan.field_selector_plans:
            value = None
            for candidate in field_plan.selectors:
                value = _extract_by_candidate(soup, candidate)
                if value:
                    break
            selector_values[field_plan.field_name] = value

    selector_description = (
        selector_values.get("description")
        or selector_values.get("content")
        or selector_values.get("body")
        or selector_values.get("text")
        or selector_values.get("details")
        or selector_values.get("full_description")
    )

    dom_description_candidates: list[str] = []
    desc_selectors = [
        "#product_description ~ p",
        "[itemprop=description]",
        ".description",
        ".product-description",
        ".job-description",
        ".company-description",
        "article p",
        "main p",
    ]

    for selector in desc_selectors:
        try:
            found_nodes = list(soup.select(selector))
        except Exception:
            found_nodes = []

        for found in found_nodes:
            text = _clean_text(found.get_text(" ", strip=True))
            if not text:
                continue
            dom_description_candidates.append(text)

    for container_selector in (
        "article",
        "main",
        ".content",
        ".job-description",
        ".description",
    ):
        container = _safe_select_one(soup, container_selector)
        if not container:
            continue

        paragraph_chunks: list[str] = []
        for node in container.select("p"):
            text = _clean_text(node.get_text(" ", strip=True))
            if not text:
                continue

            lowered = text.lower()
            if lowered.startswith("location:") or lowered.startswith("posted:"):
                continue

            paragraph_chunks.append(text)

        if paragraph_chunks:
            dom_description_candidates.append(" ".join(paragraph_chunks[:6]))

    json_ld_description = None
    for payload in json_ld_payloads:
        value = payload.get("description") or payload.get("articleBody")
        value = _clean_text(value) if isinstance(value, str) else None
        if value:
            json_ld_description = value
            break

    description = _pick_best_description(
        selector_description,
        *dom_description_candidates[:12],
        json_ld_description,
        record=record,
    )

    page_title = None
    if soup.title and soup.title.string:
        page_title = _clean_text(soup.title.string)

    extracted_company_name = selector_values.get("company_name")
    if not extracted_company_name:
        company_selectors = [
            "h2.subtitle",
            "h2",
            ".company",
            "[class*=company]",
            ".subtitle",
        ]
        title_like_values = {
            _clean_text(str(record.get("title"))) if record.get("title") is not None else None,
            _clean_text(str(record.get("name"))) if record.get("name") is not None else None,
            _clean_text(str(page_title)) if page_title is not None else None,
        }
        title_like_values = {item for item in title_like_values if item}

        for selector in company_selectors:
            found = _safe_select_one(soup, selector)
            if not found:
                continue

            value = _clean_text(found.get_text(" ", strip=True))
            if not value:
                continue

            if value in title_like_values:
                continue

            extracted_company_name = value
            break

    if not extracted_company_name:
        for payload in json_ld_payloads:
            hiring_org = payload.get("hiringOrganization") or payload.get("organization")
            if isinstance(hiring_org, dict):
                value = hiring_org.get("name")
                value = _clean_text(str(value)) if value is not None else None
                if value:
                    extracted_company_name = value
                    break

    phone = selector_values.get("phone") or selector_values.get("contact_phone") or selector_values.get("mobile")
    if not phone:
        for link in soup.select("a[href^='tel:']"):
            phone = _clean_text(link.get_text(" ", strip=True)) or _clean_text(link.get("href", "").replace("tel:", ""))
            if phone:
                break
    if not phone:
        match = re.search(r"\+?\d[\d\s().-]{6,}\d", body_text)
        if match:
            phone = _clean_text(match.group(0))
    if not phone:
        for payload in json_ld_payloads:
            value = payload.get("telephone") or payload.get("phone")
            if isinstance(value, str):
                phone = _clean_text(value)
                if phone:
                    break

    email = selector_values.get("email") or selector_values.get("contact_email")
    if not email:
        for link in soup.select("a[href^='mailto:']"):
            email = _clean_text(link.get_text(" ", strip=True)) or _clean_text(link.get("href", "").replace("mailto:", ""))
            if email:
                break
    if not email:
        match = re.search(r"[\w.\-+]+@[\w.\-]+\.\w+", body_text)
        if match:
            email = _clean_text(match.group(0))
    if not email:
        for payload in json_ld_payloads:
            value = payload.get("email")
            if isinstance(value, str):
                email = _clean_text(value)
                if email:
                    break

    price = selector_values.get("price") or selector_values.get("amount") or selector_values.get("cost")
    if not price:
        for payload in json_ld_payloads:
            offers = payload.get("offers")
            if isinstance(offers, dict):
                value = offers.get("price") or offers.get("lowPrice") or offers.get("highPrice")
                if value is not None:
                    price = _clean_text(str(value))
                    break
            value = payload.get("price")
            if value is not None:
                price = _clean_text(str(value))
                break
    if not price:
        match = PRICE_RE.search(body_text)
        if match:
            price = _clean_text(match.group(0))

    location = selector_values.get("location") or selector_values.get("city") or selector_values.get("address")
    if not location:
        location_selectors = [
            ".location",
            ".city",
            ".address",
            "[class*=location]",
            "[class*=address]",
        ]
        for selector in location_selectors:
            found = _safe_select_one(soup, selector)
            if found:
                value = _clean_text(found.get_text(" ", strip=True))
                if value:
                    location = value
                    break
    if not location:
        match = re.search(r"\bLocation\s*:\s*(.+?)(?:\s+Posted\s*:|$)", body_text, re.I)
        if match:
            location = _clean_text(match.group(1))
    if not location:
        for payload in json_ld_payloads:
            address = payload.get("address")
            if isinstance(address, dict):
                value = (
                    address.get("addressLocality")
                    or address.get("streetAddress")
                    or address.get("addressRegion")
                )
                if value:
                    location = _clean_text(str(value))
                    break

    category = selector_values.get("category") or selector_values.get("type") or selector_values.get("industry")
    if not category:
        for payload in json_ld_payloads:
            value = payload.get("category") or payload.get("@type")
            if value:
                category = _clean_text(str(value))
                break

    date_posted = selector_values.get("date_posted")
    if not date_posted:
        date_selectors = [
            "time[datetime]",
            "time",
            ".date",
            ".posted",
            "[class*=date]",
            "[class*=posted]",
            "p.is-small.has-text-grey",
            "small",
        ]
        for selector in date_selectors:
            found = _safe_select_one(soup, selector)
            if not found:
                continue

            value = _clean_text(found.get("datetime")) if found.has_attr("datetime") else _clean_text(found.get_text(" ", strip=True))
            if not value:
                continue

            match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", value)
            if match:
                date_posted = _clean_text(match.group(1))
                break

    if not date_posted:
        match = re.search(r"\bPosted\s*:\s*(20\d{2}-\d{2}-\d{2})\b", body_text, re.I)
        if match:
            date_posted = _clean_text(match.group(1))

    if not date_posted:
        for payload in json_ld_payloads:
            value = payload.get("datePosted") or payload.get("datePublished")
            if value:
                date_posted = _clean_text(str(value))
                if date_posted:
                    break

    apply_url = selector_values.get("apply_url")
    if apply_url:
        apply_url = _clean_text(apply_url)
        if apply_url and base_url_for_links:
            apply_url = urljoin(base_url_for_links, apply_url)

    if not apply_url:
        apply_selectors = [
            "a.apply[href]",
            "a[href*='apply']",
            "a[href].button",
            "a[href][class*=apply]",
        ]
        for selector in apply_selectors:
            found = _safe_select_one(soup, selector)
            if not found or not found.get("href"):
                continue

            href = _clean_text(found.get("href"))
            if not href:
                continue

            apply_url = urljoin(base_url_for_links, href) if base_url_for_links else href
            apply_url = _clean_text(apply_url)
            if apply_url:
                break

    if not apply_url:
        current_record_url = (
            record.get("_detail_url")
            or record.get("url")
            or record.get("link")
            or record.get("source_url")
            or record.get("website")
        )
        apply_url = _clean_text(str(current_record_url)) if current_record_url else None

    for field in desired_fields:
        lowered = field.lower()

        if lowered in DETAIL_LIKE_FIELDS:
            current_value = record.get(field)
            if description:
                if not current_value or _looks_like_bad_description(str(current_value), record):
                    record[field] = description

        elif lowered == "company_name":
            current_value = _clean_text(str(record.get(field))) if record.get(field) is not None else None
            title_value = _clean_text(str(record.get("title"))) if record.get("title") is not None else None

            if extracted_company_name:
                if not current_value or (title_value and current_value == title_value):
                    record[field] = extracted_company_name

        elif lowered == "date_posted":
            if not record.get(field) and date_posted:
                record[field] = date_posted

        elif lowered == "apply_url":
            if not record.get(field) and apply_url:
                record[field] = apply_url

        elif lowered in NAME_LIKE_FIELDS:
            if not record.get(field):
                record[field] = selector_values.get(field) or page_title

        elif lowered in PHONE_LIKE_FIELDS:
            if not record.get(field):
                record[field] = phone

        elif lowered in EMAIL_LIKE_FIELDS:
            if not record.get(field):
                record[field] = email

        elif lowered in PRICE_LIKE_FIELDS:
            if not record.get(field):
                record[field] = price

        elif lowered in LOCATION_LIKE_FIELDS:
            if not record.get(field):
                record[field] = location

        elif lowered in CATEGORY_LIKE_FIELDS:
            if not record.get(field):
                record[field] = category

        elif lowered in URL_LIKE_FIELDS:
            continue

        else:
            if not record.get(field) and field in selector_values and selector_values[field]:
                record[field] = selector_values[field]

    return record