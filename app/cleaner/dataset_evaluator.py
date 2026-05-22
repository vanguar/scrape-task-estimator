from __future__ import annotations

import re

from app.export_contract import CleanedRecord, DatasetQualityReport


STRICT_LONG_TEXT_FIELDS = {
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

SOFT_DESCRIPTION_FIELDS = {
    "description",
}

DETAIL_LIKE_FIELDS = STRICT_LONG_TEXT_FIELDS | SOFT_DESCRIPTION_FIELDS

NAME_LIKE_FIELDS = {"name", "title", "product_name", "company_name"}
URL_LIKE_FIELDS = {"url", "link", "source_url", "website"}
PRICE_LIKE_FIELDS = {"price", "amount", "cost"}

PRICE_RE = re.compile(r"[$€£¥]\s?\d[\d\s,.\u00A0]*|\d[\d\s,.\u00A0]*\s?(usd|eur|gbp|uah|грн)", re.I)


def _is_filled(value) -> bool:
    return value not in (None, "", [], {})


def _clean_text(value: object) -> str | None:
    if value is None:
        return None
    text = re.sub(r"\s+", " ", str(value)).strip()
    return text or None


def _record_completeness(record: dict, desired_fields: list[str]) -> float:
    if desired_fields:
        total = len(desired_fields)
        if total == 0:
            return 0.0

        filled = 0
        for field in desired_fields:
            if _is_filled(record.get(field)):
                filled += 1
        return filled / total

    if not record:
        return 0.0

    total = len(record)
    filled = sum(1 for value in record.values() if _is_filled(value))
    return filled / total if total else 0.0


def _pick_description_value(record: dict, desired_fields: list[str]) -> str | None:
    desired_lower = [field.lower() for field in desired_fields]

    for field_name in desired_lower:
        if field_name in DETAIL_LIKE_FIELDS:
            value = record.get(field_name)
            value = _clean_text(value)
            if value:
                return value

    for field_name in DETAIL_LIKE_FIELDS:
        value = record.get(field_name)
        value = _clean_text(value)
        if value:
            return value

    return None

def _looks_like_short_semantic_description_schema(desired_fields: list[str]) -> bool:
    lowered = {field.lower() for field in desired_fields}

    if "description" not in lowered:
        return False

    # Если уже есть явно long-text поля, это не short-semantic кейс.
    if lowered & STRICT_LONG_TEXT_FIELDS:
        return False

    # Quotes / author / label-like кейсы:
    # title + description + tags (+/- url) часто означают,
    # что description — это короткое semantic поле, а не prose-text.
    has_title_like = bool(lowered & NAME_LIKE_FIELDS)
    has_tag_like = bool(lowered & {"tags", "tag_list", "labels", "categories"})
    has_url_like = bool(lowered & URL_LIKE_FIELDS)
    has_price_like = bool(lowered & PRICE_LIKE_FIELDS)

    if has_title_like and has_tag_like and not has_price_like:
        return True

    # Ещё один мягкий short-semantic кейс:
    # маленькая схема с title/name + description + url без price и без strict long-text siblings.
    if has_title_like and has_url_like and not has_price_like and len(lowered) <= 4:
        return True

    return False

def _long_text_expected(desired_fields: list[str]) -> bool:
    lowered = {field.lower() for field in desired_fields}

    # Если явно просили настоящие long-text поля — тогда да, ждём длинный текст.
    if lowered & STRICT_LONG_TEXT_FIELDS:
        return True

    # Известные short-semantic схемы не должны требовать prose-text.
    if _looks_like_short_semantic_description_schema(desired_fields):
        return False

    # Если description вообще не просили — long-text не ждём.
    if "description" not in lowered:
        return False

    # Один description рядом с title/url/price/category/location и т.п.
    # это типичный marketplace/listing schema, а не гарантия длинного описания.
    detail_like_requested = lowered & DETAIL_LIKE_FIELDS

    # Ждём long-text только если в запросе реально несколько detail-like полей.
    if len(detail_like_requested) >= 2:
        return True

    return False


def _looks_like_bad_long_description(text: str | None, record: dict) -> bool:
    text = _clean_text(text)
    if not text:
        return True

    lowered = text.lower()

    bad_markers = [
        "in stock",
        "add to basket",
        "out of stock",
        "read more",
        "click here",
        "show more",
        "learn more",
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
            tail = lowered[len(title):].strip()
            if len(tail) < 40:
                return True

    if PRICE_RE.search(text) and len(text) < 120:
        return True

    words = text.split()
    if len(words) < 8:
        return True

    alpha_words = re.findall(r"[A-Za-zА-Яа-яЄєІіЇїҐґ]{2,}", text)
    if len(alpha_words) < 6:
        return True

    phone_like_hits = len(re.findall(r"\+?\d[\d\s().\-*]{6,}\d", text))
    messenger_hits = len(
        re.findall(
            r"\b(?:telegram|whatsapp|viber|signal|wechat|line|messenger)\b",
            lowered,
            flags=re.IGNORECASE,
        )
    )
    contact_hits = len(
        re.findall(
            r"\b(?:call|phone|contact|write|text|message|dm|email|pickup|delivery|shipping|warranty|guarantee|install|installation)\b",
            lowered,
            flags=re.IGNORECASE,
        )
    )

    spec_token_hits = len(
        re.findall(
            r"\b(?:r\d{2}\b|\d{2,3}[\/x-]\d{2,3}(?:[\/x-]\d{1,3})?|et\d{1,3}|dia\s?\d+(?:[.,]\d+)?|j\d(?:[.,]\d+)?)\b",
            lowered,
            flags=re.IGNORECASE,
        )
    )

    comma_count = text.count(",")
    slash_count = text.count("/") + text.count("|")
    digit_char_count = sum(1 for ch in text if ch.isdigit())
    digit_ratio = digit_char_count / max(len(text), 1)

    unique_alpha_words = {word.lower() for word in alpha_words}
    lexical_diversity = len(unique_alpha_words) / max(len(alpha_words), 1)

    noise_score = 0

    if phone_like_hits > 0:
        noise_score += 2

    if messenger_hits > 0:
        noise_score += 2

    if contact_hits >= 2:
        noise_score += 1

    if spec_token_hits >= 8:
        noise_score += 2
    elif spec_token_hits >= 5:
        noise_score += 1

    if comma_count >= 10:
        noise_score += 1

    if slash_count >= 10:
        noise_score += 1

    if digit_ratio >= 0.20:
        noise_score += 1

    if len(text) >= 220 and lexical_diversity <= 0.55:
        noise_score += 1

    # Typical catalog / promo / contact dump:
    if len(text) >= 180 and noise_score >= 3:
        return True

    # Very long machine-like spec dumps with weak prose structure.
    if len(text) >= 260 and spec_token_hits >= 6 and lexical_diversity <= 0.60:
        return True

    # Contact / logistics heavy descriptions are weak for semantic long-text quality.
    if len(text) >= 120 and (phone_like_hits + messenger_hits >= 2) and contact_hits >= 2:
        return True

    # Long descriptions dominated by measurements / codes / enumerations.
    if len(text) >= 180 and digit_ratio >= 0.22 and (comma_count >= 8 or slash_count >= 8):
        return True

    return False


def _minimum_completeness_threshold(desired_fields: list[str]) -> float:
    field_count = len(desired_fields)

    if field_count >= 8:
        return 0.40
    if field_count >= 5:
        return 0.45
    if field_count >= 3:
        return 0.50
    return 0.34


def _has_strong_anchor_fields(record: dict) -> bool:
    for field in NAME_LIKE_FIELDS | URL_LIKE_FIELDS | PRICE_LIKE_FIELDS:
        if _is_filled(record.get(field)):
            return True
    return False


def evaluate_cleaned_dataset(
    *,
    cleaned_records: list[CleanedRecord],
    quality_report: DatasetQualityReport,
    desired_fields: list[str],
    task_text: str | None = None,
) -> tuple[list[CleanedRecord], DatasetQualityReport]:
    if not cleaned_records:
        quality_report.average_record_completeness = 0.0
        quality_report.minimum_record_completeness_threshold = _minimum_completeness_threshold(desired_fields)
        quality_report.output_records = 0
        return cleaned_records, quality_report

    completeness_values: list[float] = []

    for item in cleaned_records:
        record = item.data
        completeness = _record_completeness(record, desired_fields)
        completeness_values.append(completeness)

    quality_report.rejected_low_completeness_records = 0
    quality_report.rejected_bad_description_records = 0
    quality_report.weak_description_records = 0
    quality_report.minimum_record_completeness_threshold = _minimum_completeness_threshold(desired_fields)
    quality_report.average_record_completeness = round(
        sum(completeness_values) / len(completeness_values),
        4,
    ) if completeness_values else 0.0
    quality_report.output_records = len(cleaned_records)

    quality_report.warnings = [
        warning
        for warning in quality_report.warnings
        if "low-completeness" not in warning.lower()
        and "weak long-text" not in warning.lower()
        and "weak long-text candidates" not in warning.lower()
        and "dataset quality gate rejected all cleaned records" not in warning.lower()
    ]
    quality_report.warnings = list(dict.fromkeys(quality_report.warnings))

    return cleaned_records, quality_report