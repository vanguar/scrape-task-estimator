from __future__ import annotations

import re
from urllib.parse import urlparse


PRICE_FIELD_NAMES = {"price", "amount", "cost"}
URL_FIELD_NAMES = {"url", "link", "source_url", "website"}


def clean_text(value: object) -> object:
    if not isinstance(value, str):
        return value

    cleaned = re.sub(r"\s+", " ", value).strip()
    return cleaned or None


def normalize_url(value: object) -> object:
    if not isinstance(value, str):
        return value

    value = value.strip()
    if not value:
        return None

    parsed = urlparse(value)
    if not parsed.scheme or not parsed.netloc:
        return value

    normalized = f"{parsed.scheme}://{parsed.netloc}{parsed.path or ''}"
    if parsed.query:
        normalized += f"?{parsed.query}"

    return normalized


def normalize_price(value: object) -> tuple[object, bool]:
    if not isinstance(value, str):
        return value, False

    raw = value.strip()
    if not raw:
        return None, False

    raw = re.sub(r"\s+", " ", raw).strip()

    match = re.search(
        r"(?P<prefix>[^\d\s,.\-]+)?\s*(?P<number>\d[\d\s\u00A0.,]*\d|\d)\s*(?P<suffix>[A-Za-zА-Яа-яЄєІіЇїҐґ€$£¥₴]{1,12})?",
        raw,
        re.I,
    )
    if not match:
        return raw, False

    currency_prefix = (match.group("prefix") or "").strip()
    currency_suffix = (match.group("suffix") or "").strip()
    currency = currency_prefix or currency_suffix or None

    number_raw = (match.group("number") or "").replace("\u00A0", " ").strip()
    number_compact = re.sub(r"\s+", "", number_raw)

    if not number_compact:
        return raw, False

    if "," in number_compact and "." in number_compact:
        if number_compact.rfind(",") > number_compact.rfind("."):
            normalized_number = number_compact.replace(".", "").replace(",", ".")
        else:
            normalized_number = number_compact.replace(",", "")
    elif "," in number_compact:
        parts = number_compact.split(",")
        if len(parts[-1]) in (1, 2):
            normalized_number = number_compact.replace(".", "").replace(",", ".")
        else:
            normalized_number = number_compact.replace(",", "")
    else:
        parts = number_compact.split(".")
        if len(parts) > 2:
            normalized_number = "".join(parts[:-1]) + "." + parts[-1]
        else:
            normalized_number = number_compact

    try:
        amount = float(normalized_number)
    except ValueError:
        return raw, False

    return {
        "raw": raw,
        "currency": currency,
        "amount": amount,
    }, True


def is_effectively_empty_record(record: dict) -> bool:
    meaningful_values = []
    for value in record.values():
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        meaningful_values.append(value)

    return len(meaningful_values) == 0


def build_record_fingerprint(record: dict) -> str:
    preferred_keys = [
    "url",
    "link",
    "source_url",
    "website",
    "email",
    "contact_email",
    "phone",
    "contact_phone",
    "name",
    "title",
    "company_name",
    "price",
]

    selected_parts: list[str] = []
    lowered_keys = {str(key).lower(): key for key in record.keys()}

    for key in preferred_keys:
        original_key = lowered_keys.get(key)
        if original_key is not None:
            value = record.get(original_key)
            if value is not None:
                selected_parts.append(f"{key}={value}")

    if selected_parts:
        return "||".join(selected_parts)

    fallback_parts = []
    for key in sorted(record.keys(), key=lambda x: str(x)):
        fallback_parts.append(f"{key}={record[key]}")
    return "||".join(fallback_parts)