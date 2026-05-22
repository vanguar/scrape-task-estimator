from __future__ import annotations
from app.logging_utils import get_debug_sample_limit, log_debug_probe
import json
import logging
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, Tag

from app.runner.fact_block_extractor import RepeatedFactBlockExtractor
from app.probes.http_probe import detect_antibot_challenge
from app.schemas_builder import ListingSelectorPlan, SelectorCandidate

# Debug logger for extraction diagnostics
_log = logging.getLogger(__name__)


CARD_HINTS = (
    "product",
    "item",
    "card",
    "listing",
    "result",
    "job",
    "offer",
    "company",
    "entry",
    "record",
    "row",
    "quote",
    "country",
    "person",
    "article",
    "post",
)

PRICE_RE = re.compile(r"[$€£¥]\s?\d[\d\s,.\u00A0]*|\d[\d\s,.\u00A0]*\s?(usd|eur|gbp|uah|грн)", re.I)
EMAIL_RE = re.compile(r"[\w.\-+]+@[\w.\-]+\.\w+")
PHONE_RE = re.compile(r"\+?\d[\d\s().-]{6,}\d")

URL_FIELD_NAMES = {
    "url",
    "link",
    "source_url",
    "website",
    "product_url",
    "listing_url",
    "item_url",
    "detail_url",
    "product_link",
    "listing_link",
    "item_link",
    "ad_url",
    "post_url",
}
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

FACT_BLOCK_EXTRACTOR = RepeatedFactBlockExtractor()


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    text = re.sub(r"\s+", " ", str(value)).strip()
    return text or None

def _extract_best_price_fragment(value: str | None) -> str | None:
    text = _clean_text(value)
    if not text:
        return None

    price_with_currency_re = re.compile(
        r"(?:[$€£¥₴]\s*\d{1,3}(?:[\s\u00A0]\d{3})*(?:[.,]\d{1,2})?"
        r"|\d{1,3}(?:[\s\u00A0]\d{3})*(?:[.,]\d{1,2})?\s*(?:usd|eur|gbp|uah|грн|₴))",
        re.IGNORECASE,
    )

    matches = [
        _clean_text(match.group(0))
        for match in price_with_currency_re.finditer(text)
        if _clean_text(match.group(0))
    ]
    if matches:
        return matches[-1]

    bare_numeric_re = re.compile(
        r"^\d{1,3}(?:[\s\u00A0]\d{3})*(?:[.,]\d{1,2})?$"
    )
    if bare_numeric_re.fullmatch(text):
        return text

    return None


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


def _extract_candidate_value(node: Tag, candidate: SelectorCandidate, page_url: str) -> str | None:
    if candidate.kind != "css":
        return None

    found = _safe_select_one(node, candidate.value)
    if not found:
        return None

    if candidate.target == "attr" and candidate.attr:
        raw = found.get(candidate.attr)
        if raw is None:
            return None
        value = _clean_text(str(raw))
        if not value:
            return None
        if candidate.attr == "href":
            return urljoin(page_url, value)
        return value

    if candidate.target == "html":
        return _clean_text(str(found))

    return _clean_text(found.get_text(" ", strip=True))


def _candidate_key(tag: Tag) -> str:
    classes = sorted(tag.get("class", []))[:4]
    class_key = ".".join(classes) if classes else ""
    return f"{tag.name}|{class_key}"


def _node_score(tag: Tag) -> float:
    score = 0.0
    text = _clean_text(tag.get_text(" ", strip=True)) or ""
    links = tag.select("a[href]")
    text_len = len(text)

    if 30 <= text_len <= 1200:
        score += 2.0
    elif text_len > 0:
        score += 0.8

    if links:
        score += 1.0

    classes = " ".join(tag.get("class", [])).lower()
    if any(hint in classes for hint in CARD_HINTS):
        score += 2.0

    if tag.name in {"article", "li", "tr", "div"}:
        score += 1.2

    if tag.select_one("img"):
        score += 0.4
    if tag.select_one("[class*=price], .price, .price_color, [data-price]"):
        score += 1.2
    if tag.select_one("h1, h2, h3, h4, .title, .name, .text, .author"):
        score += 1.2

    return score


def _find_repeating_entity_nodes(soup: BeautifulSoup) -> list[Tag]:
    candidates: list[tuple[float, int, list[Tag]]] = []

    for parent in soup.find_all(["main", "section", "div", "ul", "ol", "table", "tbody", "body"]):
        children = [child for child in parent.find_all(recursive=False) if isinstance(child, Tag)]
        if len(children) < 3:
            continue

        groups: dict[str, list[Tag]] = {}
        for child in children:
            key = _candidate_key(child)
            groups.setdefault(key, []).append(child)

        for _, group in groups.items():
            if len(group) < 3:
                continue

            avg_score = sum(_node_score(item) for item in group) / len(group)

            title_like_count = sum(
                1
                for item in group
                if _safe_select_one(item, "h1, h2, h3, h4, .title, .name, .country-name, [class*=name], strong")
            )
            if title_like_count:
                avg_score += min(title_like_count, len(group)) * 0.5

            text_lengths = []
            for item in group[: min(12, len(group))]:
                text = _clean_text(item.get_text(" ", strip=True)) or ""
                text_lengths.append(len(text))

            if text_lengths:
                avg_len = sum(text_lengths) / len(text_lengths)
                if 20 <= avg_len <= 400:
                    avg_score += 1.0
                elif avg_len > 1200:
                    avg_score -= 1.5

            candidates.append((avg_score, len(group), group))

    if not candidates:
        return []

    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    best_group = candidates[0][2]

    filtered: list[Tag] = []
    for tag in best_group:
        text = _clean_text(tag.get_text(" ", strip=True))
        if text and len(text) >= 8:
            filtered.append(tag)

    return filtered


def _extract_from_json_like_obj(obj, desired_fields: list[str], page_url: str) -> list[dict]:
    if isinstance(obj, dict):
        objects = [obj]
    elif isinstance(obj, list):
        objects = [item for item in obj if isinstance(item, dict)]
    else:
        return []

    records: list[dict] = []

    for item in objects:
        record: dict = {}
        detail_url: str | None = None

        for field in desired_fields:
            lowered = field.lower()

            if lowered in NAME_FIELD_NAMES:
                value = item.get("name") or item.get("title") or item.get("headline")
            elif lowered in URL_FIELD_NAMES:
                value = item.get("url") or item.get("@id")
            elif lowered in PRICE_FIELD_NAMES:
                offers = item.get("offers")
                value = None
                if isinstance(offers, dict):
                    value = offers.get("price") or offers.get("lowPrice") or offers.get("highPrice")
                if value is None:
                    value = item.get("price")
            elif lowered in DETAIL_FIELD_NAMES:
                value = item.get("description") or item.get("articleBody")
            elif lowered in EMAIL_FIELD_NAMES:
                value = item.get("email")
            elif lowered in PHONE_FIELD_NAMES:
                value = item.get("telephone") or item.get("phone")
            elif lowered in LOCATION_FIELD_NAMES:
                address = item.get("address")
                if isinstance(address, dict):
                    value = (
                        address.get("addressLocality")
                        or address.get("streetAddress")
                        or address.get("addressRegion")
                    )
                else:
                    value = address
            elif lowered in CATEGORY_FIELD_NAMES:
                value = item.get("category") or item.get("@type")
            else:
                value = item.get(field)
                if value is None:
                    value = item.get(lowered)

            if isinstance(value, dict):
                value = json.dumps(value, ensure_ascii=False)
            elif isinstance(value, list):
                compact = [str(v).strip() for v in value if str(v).strip()]
                value = ", ".join(compact) if compact else None

            value = _clean_text(str(value)) if value is not None else None

            if lowered in URL_FIELD_NAMES and value:
                value = urljoin(page_url, value)
                detail_url = value

            record[field] = value

        if any(value is not None for value in record.values()):
            record["_detail_url"] = detail_url
            record["_source_url"] = page_url
            records.append(record)

    return records

def _same_normalized_url(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False

    pa = urlparse(a)
    pb = urlparse(b)

    return (
        (pa.scheme or "").lower() == (pb.scheme or "").lower()
        and (pa.netloc or "").lower() == (pb.netloc or "").lower()
        and (pa.path or "/").rstrip("/") == (pb.path or "/").rstrip("/")
    )


def _should_reject_json_ld_listing_record(record: dict, page_url: str) -> bool:
    if not isinstance(record, dict):
        return True

    title = _clean_text(record.get("title") or record.get("name") or record.get("product_name"))
    url_value = _clean_text(
        record.get("url")
        or record.get("link")
        or record.get("source_url")
        or record.get("website")
    )
    price_value = _clean_text(record.get("price") or record.get("amount") or record.get("cost"))
    description = _clean_text(
        record.get("description")
        or record.get("content")
        or record.get("body")
        or record.get("text")
        or record.get("details")
        or record.get("full_description")
    )

    if not title and not url_value and not description:
        return True

    if url_value and _same_normalized_url(url_value, page_url):
        parsed = urlparse(url_value)
        path = (parsed.path or "").lower()

        detail_like_path = (
            path.endswith(".html")
            or any(token in path for token in ("/obyavlenie/", "/product/", "/item/", "/detail/", "/job/", "/company/"))
            or bool(re.search(r"/\d+/?$", path))
        )

        if not detail_like_path:
            return True

    if not url_value and not price_value:
        return True

    return False


def _extract_json_ld_records(soup: BeautifulSoup, desired_fields: list[str], page_url: str) -> list[dict]:
    records: list[dict] = []

    for script in soup.select('script[type="application/ld+json"]'):
        raw = (script.string or script.get_text() or "").strip()
        if not raw:
            continue

        try:
            payload = json.loads(raw)
        except Exception:
            continue

        candidates = []
        if isinstance(payload, dict) and "@graph" in payload and isinstance(payload["@graph"], list):
            candidates.extend(payload["@graph"])
        candidates.append(payload)

        for candidate in candidates:
            extracted = _extract_from_json_like_obj(candidate, desired_fields, page_url)
            for record in extracted:
                if _should_reject_json_ld_listing_record(record, page_url):
                    continue
                records.append(record)

    return records


def _extract_embedded_json_records(html: str, desired_fields: list[str], page_url: str) -> list[dict]:
    records: list[dict] = []

    patterns = [
        r"__NEXT_DATA__\s*=\s*({.*?})\s*</script",
        r"__NUXT__\s*=\s*({.*?})\s*</script",
        r"window\.__INITIAL_STATE__\s*=\s*({.*?});",
        r"window\.__PRELOADED_STATE__\s*=\s*({.*?});",
        r"window\.__data\s*=\s*({.*?});",
    ]

    for pattern in patterns:
        for match in re.finditer(pattern, html, re.S):
            raw = match.group(1)
            try:
                payload = json.loads(raw)
            except Exception:
                continue
            records.extend(_extract_from_json_like_obj(payload, desired_fields, page_url))

    return records


def _extract_table_records(soup: BeautifulSoup, page_url: str, desired_fields: list[str]) -> list[dict]:
    best_records: list[dict] = []

    for table in soup.select("table"):
        rows = table.select("tr")
        if len(rows) < 3:
            continue

        headers = [
            _clean_text(th.get_text(" ", strip=True)) or ""
            for th in rows[0].select("th, td")
        ]
        if not headers or len(headers) < 2:
            continue

        records: list[dict] = []
        for row in rows[1:]:
            cells = row.select("td, th")
            if len(cells) != len(headers):
                continue

            row_map = {
                headers[idx].lower(): _clean_text(cell.get_text(" ", strip=True))
                for idx, cell in enumerate(cells)
            }

            record: dict = {}
            detail_url = None
            href_node = row.select_one("a[href]")
            if href_node and href_node.get("href"):
                detail_url = urljoin(page_url, href_node.get("href"))

            for field in desired_fields:
                lowered = field.lower()
                value = None

                if lowered in NAME_FIELD_NAMES:
                    for key in row_map:
                        if any(token in key for token in ("name", "title", "company", "product", "job")):
                            value = row_map[key]
                            break
                elif lowered in URL_FIELD_NAMES:
                    value = detail_url
                elif lowered in PRICE_FIELD_NAMES:
                    for key in row_map:
                        if "price" in key or "cost" in key or "amount" in key:
                            value = row_map[key]
                            break
                elif lowered in EMAIL_FIELD_NAMES:
                    for key in row_map:
                        if "email" in key:
                            value = row_map[key]
                            break
                elif lowered in PHONE_FIELD_NAMES:
                    for key in row_map:
                        if "phone" in key or "mobile" in key or "tel" in key:
                            value = row_map[key]
                            break
                elif lowered in LOCATION_FIELD_NAMES:
                    for key in row_map:
                        if any(token in key for token in ("location", "city", "address", "region")):
                            value = row_map[key]
                            break
                elif lowered in CATEGORY_FIELD_NAMES:
                    for key in row_map:
                        if "category" in key or "type" in key or "industry" in key:
                            value = row_map[key]
                            break
                else:
                    value = row_map.get(lowered)

                record[field] = value

            if any(value is not None for value in record.values()):
                record["_detail_url"] = detail_url
                record["_source_url"] = page_url
                records.append(record)

        if len(records) > len(best_records):
            best_records = records

    return best_records


def _extract_first_text_by_selectors(node: Tag, selectors: list[str]) -> str | None:
    for selector in selectors:
        found = _safe_select_one(node, selector)
        if found:
            text = _clean_text(found.get_text(" ", strip=True))
            if text:
                return text
    return None


def _extract_first_attr_by_selectors(node: Tag, selectors: list[str], attr: str) -> str | None:
    for selector in selectors:
        found = _safe_select_one(node, selector)
        if found and found.has_attr(attr):
            value = _clean_text(found.get(attr))
            if value:
                return value
    return None

def _normalize_desired_fields(fields: list[str]) -> list[str]:
    normalized: list[str] = []

    for field in fields or []:
        value = str(field).strip()
        if not value:
            continue

        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1].strip()

        if value:
            normalized.append(value)

    return normalized


def _extract_labeled_pairs_description(node: Tag) -> str | None:
    """
    Generic extraction for blocks like:
      <strong>Capital:</strong> <span>Andorra la Vella</span><br>
      <strong>Population:</strong> <span>84000</span><br>

    This is NOT site-specific: it works for any strong/b label followed by
    sibling text/tags until <br>.
    """
    parts: list[str] = []
    seen: set[str] = set()

    for label_node in node.find_all(["strong", "b"]):
        raw_label = _clean_text(label_node.get_text(" ", strip=True))
        if not raw_label:
            continue

        label = re.sub(r"\s*:\s*$", "", raw_label).strip()
        if not label:
            continue

        value_chunks: list[str] = []

        for sibling in label_node.next_siblings:
            if isinstance(sibling, Tag) and sibling.name == "br":
                break

            if isinstance(sibling, Tag):
                text = _clean_text(sibling.get_text(" ", strip=True))
            else:
                text = _clean_text(str(sibling))

            if text:
                value_chunks.append(text)

        value = _clean_text(" ".join(value_chunks))
        if not value:
            continue

        pair = f"{label}: {value}"
        lowered = pair.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        parts.append(pair)

    if parts:
        return " | ".join(parts[:10])

    return None


def _extract_quote_text(node: Tag) -> str | None:
    return (
        _extract_first_text_by_selectors(
            node,
            [".text", ".quoteText", "[itemprop=text]", "span.text", "blockquote"],
        )
        or None
    )


def _extract_quote_author(node: Tag) -> str | None:
    return (
        _extract_first_text_by_selectors(
            node,
            [".author", "[itemprop=author]", "small.author"],
        )
        or None
    )


def _extract_quote_tags(node: Tag) -> str | None:
    tags = []

    for item in _safe_select(node, ".tags a.tag, a.tag"):
        text = _clean_text(item.get_text(" ", strip=True))
        if text and text not in tags:
            tags.append(text)

    return ", ".join(tags) if tags else None


def _score_link_candidate(node: Tag, link: Tag) -> float:
    href = _clean_text(link.get("href"))
    text = _clean_text(link.get_text(" ", strip=True)) or ""

    if not href:
        return -999.0

    href_lower = href.lower()
    score = 0.0

    if href_lower.startswith("#") or href_lower.startswith("javascript:"):
        return -999.0
    if href_lower.startswith(("mailto:", "tel:")):
        return -999.0

    if any(token in href_lower for token in ("/author/", "/profile/", "/people/", "/user/")):
        score += 8.0
    if any(token in href_lower for token in ("/product/", "/item/", "/detail/", "/company/", "/job/", "/catalogue/")):
        score += 6.0
    if re.search(r"/\d+/?$", href_lower):
        score += 4.0

    if any(token in href_lower for token in ("/tag/", "/category/", "/page/", "/filter/", "/search?")):
        score -= 4.0

    classes = " ".join(link.get("class", [])).lower()
    rel = " ".join(link.get("rel", [])).lower() if link.get("rel") else ""
    if "author" in classes or "author" in rel:
        score += 5.0
    if "tag" in classes:
        score -= 3.0

    parent = link.parent if isinstance(link.parent, Tag) else None
    if parent:
        parent_classes = " ".join(parent.get("class", [])).lower()
        parent_text = _clean_text(parent.get_text(" ", strip=True)) or ""
        if "author" in parent_classes or "author" in parent_text.lower():
            score += 4.0
        if "tags" in parent_classes:
            score -= 2.0

    if text:
        if 2 <= len(text) <= 80:
            score += 1.0
        if any(ch.isalpha() for ch in text):
            score += 0.5

    score += 0.25
    return score


def _pick_best_detail_href(node: Tag, page_url: str) -> str | None:
    links = _safe_select(node, "a[href]")
    if not links:
        return None

    page_domain = (urlparse(page_url).netloc or "").strip().lower()
    ranked: list[tuple[float, str]] = []

    for link in links:
        href = _clean_text(link.get("href"))
        if not href:
            continue

        abs_url = urljoin(page_url, href)
        parsed = urlparse(abs_url)

        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            continue

        score = _score_link_candidate(node, link)
        if score < 0:
            continue

        candidate_domain = (parsed.netloc or "").strip().lower()
        candidate_path = (parsed.path or "").strip().lower()

        if candidate_domain == page_domain:
            score += 8.0
        else:
            score -= 10.0

        if candidate_path.endswith(".html"):
            score += 4.0

        if "/jobs/" in candidate_path or "/job/" in candidate_path:
            score += 6.0

        if candidate_path in {"", "/", "/fake-jobs"}:
            score -= 6.0

        ranked.append((score, abs_url))

    if not ranked:
        return None

    ranked.sort(key=lambda item: item[0], reverse=True)
    best_score, best_url = ranked[0]

    if best_score < 0:
        return None

    return best_url


def _collect_small_text_fragments(node: Tag) -> list[str]:
    fragments: list[str] = []
    seen: set[str] = set()

    for child in node.find_all(["p", "span", "small", "div", "td", "li"], recursive=True):
        text = _clean_text(child.get_text(" ", strip=True))
        if not text:
            continue
        if len(text) < 2:
            continue
        if len(text) > 160:
            continue
        lowered = text.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        fragments.append(text)

    return fragments


def _extract_residual_description(node: Tag) -> str | None:
    title_text = (
        _extract_first_text_by_selectors(
            node,
            [
                "h1",
                "h2",
                "h3",
                "h4",
                ".title",
                ".name",
                ".country-name",
                "[class*=name]",
                "strong",
                "a[href]",
            ],
        )
        or ""
    ).strip()

    fragments = _collect_small_text_fragments(node)

    cleaned: list[str] = []
    seen: set[str] = set()

    for text in fragments:
        normalized = text.strip()
        lowered = normalized.lower()
        if not normalized:
            continue
        if title_text and lowered == title_text.lower():
            continue
        if title_text and lowered.startswith(title_text.lower()) and len(normalized) <= len(title_text) + 4:
            continue
        if lowered in seen:
            continue
        if _looks_like_bad_listing_description(normalized, title=title_text):
            continue

        seen.add(lowered)
        cleaned.append(normalized)

    if cleaned:
        joined = " | ".join(cleaned[:6])
        joined = _clean_text(joined[:500])
        if joined and not _looks_like_bad_listing_description(joined, title=title_text):
            return joined

    full_text = _clean_text(node.get_text(" ", strip=True)) or ""
    if title_text and full_text.lower().startswith(title_text.lower()):
        tail = full_text[len(title_text):].strip(" :-|")
        if tail and not _looks_like_bad_listing_description(tail, title=title_text):
            return _clean_text(tail[:500])

    full_trimmed = _clean_text(full_text[:500]) if len(full_text) > 40 else None
    if full_trimmed and not _looks_like_bad_listing_description(full_trimmed, title=title_text):
        return full_trimmed

    return None

def _looks_like_bad_listing_description(text: str | None, title: str | None = None) -> bool:
    text = _clean_text(text)
    if not text:
        return True

    lowered = text.lower().strip()
    normalized = re.sub(r"\s+", " ", lowered).strip(" .,:;|-")

    price_only_patterns = [
        r"(?:ціна|цена|price)?\s*:?\s*(?:від\s+)?(?:[$€£¥₴]\s*)?\d[\d\s\u00A0.,]*\s*(?:usd|eur|gbp|uah|грн|₴)?",
        r"(?:[$€£¥₴]\s*)?\d[\d\s\u00A0.,]*\s*(?:usd|eur|gbp|uah|грн|₴)?\s*(?:договірна|договорная)",
        r"(?:договірна|договорная)\s*(?:ціна|цена)?",
    ]
    for pattern in price_only_patterns:
        if re.fullmatch(pattern, normalized, re.IGNORECASE):
            return True

    if len(text) < 40:
        alpha_words = re.findall(r"[A-Za-zА-Яа-яЄєІіЇїҐґ]{2,}", text)
        if len(alpha_words) < 5:
            return True

    title_clean = _clean_text(title)
    if title_clean:
        title_lower = title_clean.lower().strip()
        if normalized == title_lower:
            return True
        if normalized.startswith(title_lower):
            tail = normalized[len(title_lower):].strip(" .,:;|-")
            if not tail or len(tail) < 30:
                return True

    if PRICE_RE.search(text):
        alpha_words = re.findall(r"[A-Za-zА-Яа-яЄєІіЇїҐґ]{2,}", text)
        if len(alpha_words) < 5:
            return True

    return False


def _pick_best_listing_description(*candidates: str | None, title: str | None = None) -> str | None:
    cleaned: list[str] = []
    seen: set[str] = set()

    for candidate in candidates:
        value = _clean_text(candidate)
        if not value:
            continue
        if value in seen:
            continue
        seen.add(value)
        cleaned.append(value)

    valid = [
        item
        for item in cleaned
        if not _looks_like_bad_listing_description(item, title=title)
    ]

    if not valid:
        return None

    valid.sort(key=len, reverse=True)
    return valid[0]


def _looks_like_title_bearing_block(node: Tag) -> bool:
    if _safe_select_one(node, "h1, h2, h3, h4, .title, .name, .country-name, [class*=name], strong"):
        return True

    text = _clean_text(node.get_text(" ", strip=True)) or ""
    if len(text) > 20 and len(text) < 400 and _safe_select_one(node, "span, small, p, div"):
        return True

    return False


def _extract_from_title_bearing_groups(
    soup: BeautifulSoup,
    page_url: str,
    desired_fields: list[str],
) -> list[dict]:
    candidates: list[tuple[float, int, list[dict]]] = []

    for parent in soup.find_all(["main", "section", "div", "ul", "ol", "body"]):
        children = [child for child in parent.find_all(recursive=False) if isinstance(child, Tag)]
        if len(children) < 3:
            continue

        groups: dict[str, list[Tag]] = {}
        for child in children:
            key = _candidate_key(child)
            groups.setdefault(key, []).append(child)

        for _, group in groups.items():
            if len(group) < 3:
                continue

            title_like_count = sum(1 for item in group if _looks_like_title_bearing_block(item))
            if title_like_count < max(2, len(group) // 2):
                continue

            records: list[dict] = []
            scored_nodes: list[Tag] = []

            for node in group:
                record: dict = {}
                for field in desired_fields:
                    lowered = field.lower()

                    if lowered in URL_FIELD_NAMES:
                        value = _pick_best_detail_href(node, page_url) or page_url
                    elif lowered in DETAIL_FIELD_NAMES:
                        value = _extract_residual_description(node)
                    else:
                        value = _infer_field_value_from_node(node, field, page_url)

                    record[field] = value

                non_empty_count = sum(1 for field in desired_fields if record.get(field))
                title_present = any(
                    record.get(field)
                    for field in desired_fields
                    if field.lower() in NAME_FIELD_NAMES
                )

                if non_empty_count == 0 or not title_present:
                    continue

                record["_detail_url"] = _pick_best_detail_href(node, page_url)
                record["_source_url"] = page_url
                record["_diagnostic_source"] = "heuristic"
                records.append(record)
                scored_nodes.append(node)

            if len(records) < 3:
                continue

            avg_score = (
                sum(_node_score(node) for node in scored_nodes[: min(12, len(scored_nodes))])
                / max(1, min(12, len(scored_nodes)))
            )
            candidates.append((avg_score, len(records), records))

    if not candidates:
        return []

    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return candidates[0][2]


def _is_noise_collection_href(href: str | None) -> bool:
    lowered = _clean_text(href)
    if not lowered:
        return True

    lowered = lowered.lower()

    if lowered.startswith(("#", "javascript:", "mailto:", "tel:")):
        return True

    noise_tokens = (
        "/page/",
        "?page=",
        "&page=",
        "?p=",
        "&p=",
        "/tag/",
        "/tags/",
        "/category/",
        "/categories/",
        "/author/",
        "/authors/",
        "/filter/",
        "?sort=",
        "&sort=",
        "?view=",
        "&view=",
        "/search?",
    )
    return any(token in lowered for token in noise_tokens)


def _extract_from_anchor_collection_groups(
    soup: BeautifulSoup,
    page_url: str,
    desired_fields: list[str],
) -> list[dict]:
    candidates: list[tuple[int, float, list[dict]]] = []

    for parent in soup.find_all(["main", "section", "div", "ul", "ol", "body"]):
        children = [child for child in parent.find_all(recursive=False) if isinstance(child, Tag)]
        if len(children) < 3:
            continue

        records: list[dict] = []
        matched_nodes: list[Tag] = []

        for child in children:
            link = _safe_select_one(child, "a[href]")
            if not link:
                continue

            href = _clean_text(link.get("href"))
            if not href or _is_noise_collection_href(href):
                continue

            anchor_text = _clean_text(link.get_text(" ", strip=True))
            if not anchor_text or len(anchor_text) < 3:
                continue

            abs_url = urljoin(page_url, href)

            record: dict = {}
            for field in desired_fields:
                lowered = field.lower()

                if lowered in NAME_FIELD_NAMES:
                    value = anchor_text
                elif lowered in URL_FIELD_NAMES:
                    value = abs_url
                else:
                    value = _infer_field_value_from_node(child, field, page_url)

                record[field] = value

            name_present = any(
                record.get(field)
                for field in desired_fields
                if field.lower() in NAME_FIELD_NAMES
            )
            non_url_nonempty = sum(
                1
                for field in desired_fields
                if field.lower() not in URL_FIELD_NAMES and record.get(field)
            )

            if not name_present and non_url_nonempty == 0:
                continue

            record["_detail_url"] = abs_url
            record["_source_url"] = page_url
            record["_diagnostic_source"] = "heuristic"
            records.append(record)
            matched_nodes.append(child)

        if len(records) < 3:
            continue

        avg_score = (
            sum(_node_score(node) for node in matched_nodes[: min(12, len(matched_nodes))])
            / max(1, min(12, len(matched_nodes)))
        )
        candidates.append((len(records), avg_score, records))

    if not candidates:
        return []

    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return candidates[0][2]


def _infer_field_value_from_node(node: Tag, field_name: str, page_url: str) -> str | None:
    lowered = field_name.lower()
    text = _clean_text(node.get_text(" ", strip=True)) or ""

    quote_text = _extract_quote_text(node)
    quote_author = _extract_quote_author(node)
    quote_tags = _extract_quote_tags(node)

    if lowered in NAME_FIELD_NAMES:
        if quote_text:
            return quote_text

        return (
            _extract_first_attr_by_selectors(node, ["a[title]"], "title")
            or _extract_first_text_by_selectors(
                node,
                [
                    "h1",
                    "h2",
                    "h3",
                    "h4",
                    ".title",
                    ".name",
                    ".country-name",
                    "[class*=name]",
                    "[itemprop=name]",
                    "strong",
                    "a[href]",
                ],
            )
            or _clean_text(text[:180])
        )

    if lowered in URL_FIELD_NAMES:
        href = _pick_best_detail_href(node, page_url)
        return href or page_url

    if lowered in PRICE_FIELD_NAMES:
        direct = _extract_first_text_by_selectors(
            node,
            [".price_color", ".price", "[class*=price]", "[data-price]"],
        )
        direct_price = _extract_best_price_fragment(direct)
        if direct_price:
            return direct_price

        fallback_price = _extract_best_price_fragment(text)
        if fallback_price:
            return fallback_price

        return None

    if lowered in EMAIL_FIELD_NAMES:
        href = _extract_first_attr_by_selectors(node, ["a[href^='mailto:']"], "href")
        if href:
            return href.replace("mailto:", "").strip()
        match = EMAIL_RE.search(text)
        return _clean_text(match.group(0)) if match else None

    if lowered in PHONE_FIELD_NAMES:
        href = _extract_first_attr_by_selectors(node, ["a[href^='tel:']"], "href")
        if href:
            return href.replace("tel:", "").strip()
        match = PHONE_RE.search(text)
        return _clean_text(match.group(0)) if match else None

    if lowered in DETAIL_FIELD_NAMES:
        quote_desc = None
        if quote_author or quote_tags:
            parts = []
            if quote_author:
                parts.append(f"Author: {quote_author}")
            if quote_tags:
                parts.append(f"Tags: {quote_tags}")
            quote_desc = " | ".join(parts)

        title_hint = (
            quote_text
            or _extract_first_attr_by_selectors(node, ["a[title]"], "title")
            or _extract_first_text_by_selectors(
                node,
                [
                    "h1",
                    "h2",
                    "h3",
                    "h4",
                    ".title",
                    ".name",
                    ".country-name",
                    "[class*=name]",
                    "[itemprop=name]",
                    "strong",
                    "a[href]",
                ],
            )
        )

        labeled_desc = _extract_labeled_pairs_description(node)

        selector_desc = _extract_first_text_by_selectors(
            node,
            [
                ".description",
                ".summary",
                ".product-description",
                ".job-description",
                ".company-description",
                ".country-capital",
                ".country-population",
                ".country-area",
                "[itemprop=description]",
                "p",
                "small",
            ],
        )

        residual_desc = _extract_residual_description(node)
        full_desc = _clean_text(text[:500]) if len(text) > 40 else None

        return _pick_best_listing_description(
            quote_desc,
            labeled_desc,
            selector_desc,
            residual_desc,
            full_desc,
            title=title_hint,
        )

    if lowered in {"company", "company_name", "employer"}:
        return _extract_first_text_by_selectors(
            node,
            [".company", ".subtitle.company", "[class*=company]"],
        )

    if lowered in LOCATION_FIELD_NAMES:
        return _extract_first_text_by_selectors(
            node,
            [
                ".location",
                ".city",
                ".address",
                ".country-capital",
                "[class*=location]",
                "[class*=address]",
            ],
        )

    if lowered in CATEGORY_FIELD_NAMES:
        return _extract_first_text_by_selectors(
            node,
            [".category", ".type", ".industry", "[class*=category]", "[class*=type]"],
        )

    # Generic fallback:
    # Strategy 1: field-like class names
    class_selectors = [
        f".{lowered}",
        f"[class*='{lowered}']",
        f"[class*='-{lowered}']",
        f"[data-{lowered}]",
    ]
    for selector in class_selectors:
        value = _extract_first_text_by_selectors(node, [selector])
        if value:
            return value

    # Strategy 2: "Label: Value" text pattern
    label_pattern = re.compile(
        rf"\b{re.escape(field_name)}\s*[:：]\s*([^\n|]+)",
        re.IGNORECASE,
    )
    match = label_pattern.search(text)
    if match:
        return _clean_text(match.group(1))

    return None


def _extract_from_entity_nodes(entity_nodes: list[Tag], page_url: str, desired_fields: list[str]) -> list[dict]:
    records: list[dict] = []

    for node in entity_nodes:
        record: dict = {}
        detail_url = _pick_best_detail_href(node, page_url)

        for field in desired_fields:
            value = _infer_field_value_from_node(node, field, page_url)
            if field.lower() in URL_FIELD_NAMES and detail_url:
                value = detail_url
            record[field] = value

        if any(value is not None for value in record.values()):
            record["_detail_url"] = detail_url
            record["_source_url"] = page_url
            records.append(record)

    return records


def _pick_best_container_nodes(
    soup: BeautifulSoup,
    selector_plan: ListingSelectorPlan,
) -> list[Tag]:
    ranked: list[tuple[float, list[Tag]]] = []

    for candidate in selector_plan.container_selectors:
        if candidate.kind != "css":
            continue

        nodes = _safe_select(soup, candidate.value)
        if len(nodes) < 2:
            continue

        avg_score = sum(_node_score(node) for node in nodes[: min(12, len(nodes))]) / max(1, min(12, len(nodes)))
        candidate_conf = float(candidate.confidence or 0.0)
        score = (len(nodes) * 0.2) + avg_score + candidate_conf * 2.0
        ranked.append((score, nodes))

    if ranked:
        ranked.sort(key=lambda item: item[0], reverse=True)
        return ranked[0][1]

    return []


def _fallback_container_nodes_for_selector_plan(
    soup: BeautifulSoup,
    selector_plan: ListingSelectorPlan,
) -> list[Tag]:
    container_nodes = _pick_best_container_nodes(soup, selector_plan)
    if container_nodes:
        return container_nodes

    if selector_plan.field_selector_plans:
        common_nodes = _safe_select(
            soup,
            "article.product_pod, .quote, .product, .product-item, .item, .card, .listing, .result, .job, .offer, .country, .person, .article, .post, li article",
        )
        if len(common_nodes) >= 2:
            return common_nodes

        repeated_nodes = _find_repeating_entity_nodes(soup)
        if len(repeated_nodes) >= 2:
            return repeated_nodes

    return []


def _match_field_plan(selector_plan: ListingSelectorPlan, field: str):
    for field_plan in selector_plan.field_selector_plans:
        if field_plan.field_name == field:
            return field_plan
    return None


def _extract_by_selector_plan(
    soup: BeautifulSoup,
    page_url: str,
    desired_fields: list[str],
    selector_plan: ListingSelectorPlan,
) -> list[dict]:
    container_nodes = _fallback_container_nodes_for_selector_plan(soup, selector_plan)

    if not container_nodes:
        return []

    records: list[dict] = []

    for node in container_nodes:
        record: dict = {}
        detail_url = None
        selector_hit = False

        for candidate in selector_plan.link_selectors:
            value = _extract_candidate_value(node, candidate, page_url)
            if value:
                detail_url = value
                selector_hit = True
                break

        for field in desired_fields:
            lowered = field.lower()
            value = None

            field_plan = _match_field_plan(selector_plan, field)
            if field_plan:
                for candidate in field_plan.selectors:
                    value = _extract_candidate_value(node, candidate, page_url)
                    if value:
                        selector_hit = True
                        break

            if not value and lowered in NAME_FIELD_NAMES:
                for candidate in selector_plan.title_selectors:
                    value = _extract_candidate_value(node, candidate, page_url)
                    if value:
                        selector_hit = True
                        break

            if not value and lowered in URL_FIELD_NAMES:
                value = detail_url

            if lowered in URL_FIELD_NAMES and value and not detail_url:
                detail_url = value

            if not value and lowered in PRICE_FIELD_NAMES:
                for candidate in selector_plan.price_selectors:
                    raw_value = _extract_candidate_value(node, candidate, page_url)
                    value = _extract_best_price_fragment(raw_value)
                    if value:
                        selector_hit = True
                        break

            if not value and field_plan and field_plan.fallback_to_heuristics:
                value = _infer_field_value_from_node(node, field, page_url)

            if lowered in PRICE_FIELD_NAMES:
                value = _extract_best_price_fragment(value)

            record[field] = value

        non_empty_count = sum(1 for field in desired_fields if record.get(field))
        if non_empty_count == 0:
            continue

        inferred_url = None
        if not detail_url:
            inferred_url = (
                record.get("url")
                or record.get("link")
                or record.get("source_url")
                or record.get("website")
                or record.get("product_url")
                or record.get("listing_url")
                or record.get("item_url")
                or record.get("detail_url")
                or record.get("product_link")
                or record.get("listing_link")
                or record.get("item_link")
                or record.get("ad_url")
                or record.get("post_url")
            )
            detail_url = _clean_text(str(inferred_url)) if inferred_url else None

        page_domain = (urlparse(page_url).netloc or "").strip().lower()
        current_detail_domain = (urlparse(detail_url).netloc or "").strip().lower() if detail_url else ""
        current_detail_path = (urlparse(detail_url).path or "").strip().lower() if detail_url else ""

        best_detail_url = _pick_best_detail_href(node, page_url)
        best_detail_domain = (urlparse(best_detail_url).netloc or "").strip().lower() if best_detail_url else ""

        detail_url_looks_bad = False
        if detail_url:
            if current_detail_domain and current_detail_domain != page_domain:
                detail_url_looks_bad = True
            elif current_detail_path in {"", "/"}:
                detail_url_looks_bad = True

        if (not detail_url or detail_url_looks_bad) and best_detail_url and best_detail_domain == page_domain:
            detail_url = best_detail_url

        for url_field in (
            "url",
            "link",
            "source_url",
            "website",
            "product_url",
            "listing_url",
            "item_url",
            "detail_url",
            "product_link",
            "listing_link",
            "item_link",
            "ad_url",
            "post_url",
        ):
            if url_field not in record:
                continue

            current_value = record.get(url_field)
            current_value = _clean_text(str(current_value)) if current_value else None

            current_domain = (urlparse(current_value).netloc or "").strip().lower() if current_value else ""
            current_path = (urlparse(current_value).path or "").strip().lower() if current_value else ""

            current_value_looks_bad = False
            if current_value:
                if current_domain and current_domain != page_domain:
                    current_value_looks_bad = True
                elif current_path in {"", "/"}:
                    current_value_looks_bad = True

            if detail_url and (not current_value or current_value_looks_bad):
                record[url_field] = detail_url

        record["_detail_url"] = detail_url
        record["_source_url"] = page_url
        record["_diagnostic_source"] = "selector" if selector_hit else "heuristic"
        records.append(record)

    return records


def _dedupe_records(records: list[dict], desired_fields: list[str]) -> list[dict]:
    seen: set[str] = set()
    result: list[dict] = []

    for record in records:
        signature_parts = []
        for field in desired_fields[:6]:
            signature_parts.append(str(record.get(field) or "").strip().lower())
        signature_parts.append(str(record.get("_detail_url") or "").strip().lower())
        signature = "|".join(signature_parts)

        if signature in seen:
            continue
        seen.add(signature)
        result.append(record)

    return result


def extract_listing_records(
    page_url: str,
    html: str,
    desired_fields: list[str],
    selector_plan: ListingSelectorPlan | None = None,
) -> list[dict]:
    desired_fields = _normalize_desired_fields(desired_fields)
    debug_limit = get_debug_sample_limit()

    log_debug_probe(
        "listing_extractor_start",
        page_url=page_url,
        html_len=len(html),
        desired_fields=desired_fields[:debug_limit],
    )
    log_debug_probe(
        "listing_extractor_html_preview",
        page_url=page_url,
        html_preview=html[:500],
    )

    challenge = detect_antibot_challenge(html)
    if challenge:
        log_debug_probe(
            "listing_extractor_antibot_challenge_detected",
            page_url=page_url,
            challenge_type=challenge,
            html_len=len(html),
        )
        return []

    soup = BeautifulSoup(html, "lxml")

    all_records: list[dict] = []

    if selector_plan:
        selector_records = _extract_by_selector_plan(soup, page_url, desired_fields, selector_plan)
        all_records.extend(selector_records)

    if len(all_records) < 2:
        json_ld_records = _extract_json_ld_records(soup, desired_fields, page_url)
        for record in json_ld_records:
            record.setdefault("_diagnostic_source", "json_ld")
        all_records.extend(json_ld_records)

    if len(all_records) < 3:
        embedded_records = _extract_embedded_json_records(html, desired_fields, page_url)
        for record in embedded_records:
            record.setdefault("_diagnostic_source", "embedded_json")
        all_records.extend(embedded_records)

    if len(all_records) < 3:
        table_records = _extract_table_records(soup, page_url, desired_fields)
        for record in table_records:
            record.setdefault("_diagnostic_source", "table")
        all_records.extend(table_records)

    # IMPORTANT:
    # Heuristic repeated container/card extraction should run BEFORE fact_block.
    # For pages like .country grids, fact_block may return a small early subset,
    # preventing the more accurate repeated-container path from running.
    if len(all_records) < 3:
        item_nodes = _safe_select(soup, "article.product_pod")
        if not item_nodes:
            item_nodes = _safe_select(
                soup,
                ".product, .product-item, .item, .card, .listing, .result, .job, .offer, .country, .person, .article, .post, li article",
            )
        if item_nodes:
            heuristic_records = _extract_from_entity_nodes(item_nodes, page_url, desired_fields)
            for record in heuristic_records:
                record.setdefault("_diagnostic_source", "heuristic")
            all_records.extend(heuristic_records)

        if len(all_records) < 3:
            repeated_nodes = _find_repeating_entity_nodes(soup)
            if repeated_nodes:
                repeated_records = _extract_from_entity_nodes(repeated_nodes, page_url, desired_fields)
                for record in repeated_records:
                    record.setdefault("_diagnostic_source", "heuristic")
                all_records.extend(repeated_records)

        if len(all_records) < 3:
            fact_block_records = FACT_BLOCK_EXTRACTOR.extract(
                page_url=page_url,
                html=html,
                desired_fields=desired_fields,
            )
            for record in fact_block_records:
                record.setdefault("_diagnostic_source", "fact_block")
            all_records.extend(fact_block_records)

        if len(all_records) < 3:
            title_group_records = _extract_from_title_bearing_groups(
                soup=soup,
                page_url=page_url,
                desired_fields=desired_fields,
            )
            for record in title_group_records:
                record.setdefault("_diagnostic_source", "heuristic")
            all_records.extend(title_group_records)

    if len(all_records) < 3:
        repeated_nodes = _find_repeating_entity_nodes(soup)
        if repeated_nodes:
            repeated_records = _extract_from_entity_nodes(repeated_nodes, page_url, desired_fields)
            for record in repeated_records:
                record.setdefault("_diagnostic_source", "heuristic")
            all_records.extend(repeated_records)

    all_records = _dedupe_records(all_records, desired_fields)
    return all_records