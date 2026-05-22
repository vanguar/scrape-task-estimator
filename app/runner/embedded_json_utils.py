from __future__ import annotations

import json
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup


EMBEDDED_ASSIGNMENT_PATTERNS = [
    r"__NEXT_DATA__\s*=\s*({.*?})\s*(?:;|</script)",
    r"__NUXT__\s*=\s*({.*?})\s*(?:;|</script)",
    r"window\.__INITIAL_STATE__\s*=\s*({.*?})\s*(?:;|</script)",
    r"window\.__PRELOADED_STATE__\s*=\s*({.*?})\s*(?:;|</script)",
    r"window\.__data\s*=\s*({.*?})\s*(?:;|</script)",
]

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

RECORD_HINT_KEYS = {
    "id",
    "slug",
    "name",
    "title",
    "headline",
    "description",
    "summary",
    "url",
    "canonicalurl",
    "canonical_url",
    "price",
    "amount",
    "category",
    "type",
    "email",
    "phone",
    "telephone",
    "__typename",
}
ARRAY_PRIORITY_KEYS = {
    "items",
    "results",
    "records",
    "products",
    "posts",
    "articles",
    "docs",
    "guides",
    "children",
    "nodes",
    "edges",
    "entries",
    "data",
}
WRAPPER_KEYS = {
    "props",
    "pageprops",
    "page_props",
    "initialstate",
    "initial_state",
    "preloadedstate",
    "preloaded_state",
    "state",
    "payload",
    "data",
    "result",
    "response",
}


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    text = re.sub(r"\s+", " ", value).strip()
    return text or None


def _normalize_simple_value(value):
    if value is None:
        return None

    if isinstance(value, (str, int, float, bool)):
        text = str(value).strip()
        return text or None

    if isinstance(value, list):
        compact = [str(v).strip() for v in value if str(v).strip()]
        return ", ".join(compact) if compact else None

    if isinstance(value, dict):
        for key in ("url", "name", "title", "value", "label", "text", "@id", "slug"):
            candidate = value.get(key)
            if candidate is not None:
                text = str(candidate).strip()
                if text:
                    return text
        return None

    text = str(value).strip()
    return text or None


def _iter_nodes(value, path: str = ""):
    yield path, value

    if isinstance(value, dict):
        for key, item in value.items():
            next_path = f"{path}.{key}" if path else str(key)
            yield from _iter_nodes(item, next_path)

    elif isinstance(value, list):
        for idx, item in enumerate(value):
            next_path = f"{path}.{idx}" if path else str(idx)
            yield from _iter_nodes(item, next_path)


def _iter_dicts(value):
    for _, node in _iter_nodes(value):
        if isinstance(node, dict):
            yield node


def _unwrap_common_wrappers(payload):
    current = payload

    for _ in range(6):
        if isinstance(current, dict):
            keys_lower = {str(k).lower(): k for k in current.keys()}

            moved = False
            for token in WRAPPER_KEYS:
                original = keys_lower.get(token)
                if original is not None and isinstance(current[original], (dict, list)):
                    current = current[original]
                    moved = True
                    break

            if moved:
                continue

        break

    return current


def _dict_scalar_density(item: dict) -> float:
    if not item:
        return 0.0
    total = len(item)
    scalar_count = sum(
        1 for v in item.values()
        if isinstance(v, (str, int, float, bool)) or v is None
    )
    return scalar_count / total


def _dict_hint_score(item: dict, desired_fields: list[str]) -> float:
    if not isinstance(item, dict) or not item:
        return 0.0

    keys_lower = {str(key).lower() for key in item.keys()}
    desired_lower = {field.lower() for field in desired_fields}

    score = 0.0

    overlap = keys_lower & desired_lower
    score += len(overlap) * 3.0

    hint_overlap = keys_lower & RECORD_HINT_KEYS
    score += len(hint_overlap) * 1.5

    if "id" in keys_lower:
        score += 1.0
    if "slug" in keys_lower:
        score += 1.0
    if "title" in keys_lower or "name" in keys_lower:
        score += 2.0
    if "url" in keys_lower or "canonicalurl" in keys_lower or "canonical_url" in keys_lower:
        score += 2.0
    if "description" in keys_lower or "summary" in keys_lower:
        score += 1.5
    if "price" in keys_lower or "amount" in keys_lower:
        score += 1.5

    score += _dict_scalar_density(item) * 2.0
    return score


def _score_array_candidate(path: str, arr: list, desired_fields: list[str]) -> float:
    dict_items = [item for item in arr if isinstance(item, dict)]
    if len(dict_items) < 1:
        return 0.0

    score = 0.0
    score += min(len(dict_items), 50) * 0.25

    sample = dict_items[: min(8, len(dict_items))]
    avg_item_score = sum(_dict_hint_score(item, desired_fields) for item in sample) / max(len(sample), 1)
    score += avg_item_score * 2.5

    path_lower = path.lower()
    for token in ARRAY_PRIORITY_KEYS:
        if token in path_lower:
            score += 3.0

    key_sets = [set(map(str.lower, item.keys())) for item in sample if isinstance(item, dict)]
    if key_sets:
        common = set.intersection(*key_sets) if len(key_sets) > 1 else key_sets[0]
        score += min(len(common), 10) * 0.4

    return score


def find_embedded_json_candidate_arrays(payload, desired_fields: list[str], limit: int = 8) -> list[dict]:
    payload = _unwrap_common_wrappers(payload)
    candidates: list[dict] = []

    for path, node in _iter_nodes(payload):
        if not isinstance(node, list):
            continue

        dict_items = [item for item in node if isinstance(item, dict)]
        if not dict_items:
            continue

        score = _score_array_candidate(path, node, desired_fields)
        if score <= 0:
            continue

        sample_keys = sorted(
            {
                str(key).lower()
                for item in dict_items[: min(5, len(dict_items))]
                for key in item.keys()
            }
        )[:20]

        candidates.append(
            {
                "path": path or "<root>",
                "score": round(score, 2),
                "dict_items": len(dict_items),
                "sample_keys": sample_keys,
            }
        )

    candidates.sort(key=lambda item: (item["score"], item["dict_items"]), reverse=True)
    return candidates[:limit]


def _find_best_record_arrays(payload, desired_fields: list[str]) -> list[list[dict]]:
    payload = _unwrap_common_wrappers(payload)
    candidates: list[tuple[float, str, list[dict]]] = []

    for path, node in _iter_nodes(payload):
        if not isinstance(node, list):
            continue

        dict_items = [item for item in node if isinstance(item, dict)]
        if not dict_items:
            continue

        score = _score_array_candidate(path, node, desired_fields)
        if score <= 0:
            continue

        candidates.append((score, path, dict_items))

    if not candidates:
        return []

    candidates.sort(key=lambda x: (x[0], len(x[2])), reverse=True)

    best_arrays: list[list[dict]] = []
    seen_signatures: set[str] = set()

    for score, path, arr in candidates[:6]:
        first_keys = sorted(str(k).lower() for k in arr[0].keys())[:12] if arr else []
        signature = f"{path}|{len(arr)}|{','.join(first_keys)}"
        if signature in seen_signatures:
            continue
        seen_signatures.add(signature)
        best_arrays.append(arr)

    return best_arrays


def _pick_field_value(item: dict, field_name: str):
    lowered = field_name.lower()

    if lowered in NAME_FIELD_NAMES:
        value = item.get("name") or item.get("title") or item.get("headline")

    elif lowered in URL_FIELD_NAMES:
        value = (
            item.get("url")
            or item.get("@id")
            or item.get("canonicalUrl")
            or item.get("canonical_url")
            or item.get("href")
        )

    elif lowered in PRICE_FIELD_NAMES:
        offers = item.get("offers")
        value = None
        if isinstance(offers, dict):
            value = offers.get("price") or offers.get("lowPrice") or offers.get("highPrice")
        if value is None:
            value = item.get("price") or item.get("amount") or item.get("cost")

    elif lowered in DETAIL_FIELD_NAMES:
        value = item.get("description") or item.get("articleBody") or item.get("summary") or item.get("excerpt")

    elif lowered in EMAIL_FIELD_NAMES:
        value = item.get("email") or item.get("contact_email")

    elif lowered in PHONE_FIELD_NAMES:
        value = item.get("telephone") or item.get("phone") or item.get("mobile")

    elif lowered in LOCATION_FIELD_NAMES:
        address = item.get("address") or item.get("location")
        if isinstance(address, dict):
            value = (
                address.get("addressLocality")
                or address.get("streetAddress")
                or address.get("addressRegion")
                or address.get("name")
            )
        else:
            value = address or item.get("city")

    elif lowered in CATEGORY_FIELD_NAMES:
        value = item.get("category") or item.get("@type") or item.get("type") or item.get("industry")

    else:
        value = item.get(field_name)
        if value is None:
            value = item.get(lowered)

    return _normalize_simple_value(value)


def _map_item_to_record(item: dict, desired_fields: list[str], page_url: str) -> dict | None:
    record: dict = {}
    detail_url = None

    for field in desired_fields:
        value = _pick_field_value(item, field)

        if field.lower() in URL_FIELD_NAMES and value:
            value = urljoin(page_url, value)
            detail_url = value

        record[field] = value

    if not any(value is not None for value in record.values()):
        return None

    record["_detail_url"] = detail_url
    record["_source_url"] = page_url
    record["_diagnostic_source"] = "embedded_json"
    return record


def _record_signature(record: dict) -> str:
    return "|".join(
        f"{key}={str(record.get(key) or '').strip().lower()}"
        for key in sorted(k for k in record.keys() if not k.startswith("_"))
    )


def map_embedded_records(payload, desired_fields: list[str], page_url: str) -> list[dict]:
    payload = _unwrap_common_wrappers(payload)

    records: list[dict] = []
    seen_signatures: set[str] = set()

    best_arrays = _find_best_record_arrays(payload, desired_fields)

    for arr in best_arrays:
        for item in arr:
            record = _map_item_to_record(item, desired_fields, page_url)
            if not record:
                continue

            signature = _record_signature(record)
            if signature in seen_signatures:
                continue
            seen_signatures.add(signature)
            records.append(record)

        if len(records) >= 5:
            return records

    best_single: tuple[float, dict] | None = None
    for item in _iter_dicts(payload):
        score = _dict_hint_score(item, desired_fields)
        if score < 4.0:
            continue
        if best_single is None or score > best_single[0]:
            best_single = (score, item)

    if best_single is not None:
        record = _map_item_to_record(best_single[1], desired_fields, page_url)
        if record:
            signature = _record_signature(record)
            if signature not in seen_signatures:
                records.append(record)

    return records


def _parse_json_payload(raw: str):
    raw = (raw or "").strip()
    if not raw:
        return None

    try:
        return json.loads(raw)
    except Exception:
        return None


def _extract_balanced_json_after_marker(script_text: str, marker_pattern: str):
    match = re.search(marker_pattern, script_text, re.I | re.S)
    if not match:
        return None

    start = match.end()
    while start < len(script_text) and script_text[start].isspace():
        start += 1

    if start >= len(script_text) or script_text[start] not in "{[":
        return None

    opener = script_text[start]
    closer = "}" if opener == "{" else "]"

    depth = 0
    in_string = False
    escape = False

    for idx in range(start, len(script_text)):
        ch = script_text[idx]

        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue

        if ch == '"':
            in_string = True
            continue

        if ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0:
                raw = script_text[start:idx + 1]
                return _parse_json_payload(raw)

    return None


def extract_embedded_json_payloads(html: str) -> list[tuple[str, object]]:
    payloads: list[tuple[str, object]] = []
    seen_signatures: set[str] = set()

    def add_payload(source: str, parsed):
        if parsed is None:
            return
        try:
            signature = json.dumps(parsed, ensure_ascii=False, sort_keys=True)[:5000]
        except Exception:
            signature = f"{type(parsed).__name__}:{id(parsed)}"

        if signature in seen_signatures:
            return
        seen_signatures.add(signature)
        payloads.append((source, parsed))

    # 1) BeautifulSoup-based extraction first
    soup = BeautifulSoup(html, "lxml")

    for script in soup.find_all("script"):
        script_id = (script.get("id") or "").strip()
        script_type = (script.get("type") or "").strip().lower()
        script_text = script.string or script.get_text() or ""
        script_text = script_text.strip()

        if not script_text:
            continue

        if script_id == "__NEXT_DATA__":
            add_payload("script#__NEXT_DATA__", _parse_json_payload(script_text))

        if script_type == "application/json":
            add_payload("script[type=application/json]", _parse_json_payload(script_text))

        if script_type == "application/ld+json":
            add_payload("script[type=application/ld+json]", _parse_json_payload(script_text))

        marker_map = {
            "__NEXT_DATA__": r"__NEXT_DATA__\s*=\s*",
            "__NUXT__": r"__NUXT__\s*=\s*",
            "__INITIAL_STATE__": r"window\.__INITIAL_STATE__\s*=\s*",
            "__PRELOADED_STATE__": r"window\.__PRELOADED_STATE__\s*=\s*",
            "__data": r"window\.__data\s*=\s*",
        }

        for source_name, marker_pattern in marker_map.items():
            parsed = _extract_balanced_json_after_marker(script_text, marker_pattern)
            add_payload(f"inline:{source_name}", parsed)

    # 2) Regex fallback over full HTML
    for pattern in EMBEDDED_ASSIGNMENT_PATTERNS:
        for match in re.finditer(pattern, html, re.S | re.I):
            raw = match.group(1)
            add_payload("regex_assignment", _parse_json_payload(raw))

    for match in re.finditer(
        r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>',
        html,
        re.S | re.I,
    ):
        add_payload("regex_script#__NEXT_DATA__", _parse_json_payload(match.group(1)))

    for match in re.finditer(
        r'<script[^>]+type=["\']application/json["\'][^>]*>(.*?)</script>',
        html,
        re.S | re.I,
    ):
        add_payload("regex_application_json", _parse_json_payload(match.group(1)))

    return payloads


def build_embedded_json_diagnostics(payload, desired_fields: list[str]) -> list[str]:
    diagnostics: list[str] = []

    candidate_arrays = find_embedded_json_candidate_arrays(payload, desired_fields, limit=5)
    if not candidate_arrays:
        diagnostics.append("Embedded JSON diagnostics: no candidate dict-arrays found in payload.")
        return diagnostics

    diagnostics.append(
        f"Embedded JSON diagnostics: candidate array count={len(candidate_arrays)}."
    )

    for idx, item in enumerate(candidate_arrays, start=1):
        sample_keys = ", ".join(item["sample_keys"][:8]) if item["sample_keys"] else "none"
        diagnostics.append(
            "Embedded JSON diagnostics: "
            f"candidate#{idx} path={item['path']} score={item['score']} "
            f"dict_items={item['dict_items']} sample_keys=[{sample_keys}]"
        )

    return diagnostics


def extract_embedded_json_records(html: str, desired_fields: list[str], page_url: str) -> list[dict]:
    records: list[dict] = []
    seen_signatures: set[str] = set()

    for _, payload in extract_embedded_json_payloads(html):
        for record in map_embedded_records(payload, desired_fields, page_url):
            signature = _record_signature(record)
            if signature in seen_signatures:
                continue
            seen_signatures.add(signature)
            records.append(record)

    return records