from __future__ import annotations

from app.cleaner.normalizers import (
    PRICE_FIELD_NAMES,
    URL_FIELD_NAMES,
    build_record_fingerprint,
    clean_text,
    is_effectively_empty_record,
    normalize_price,
    normalize_url,
)
from app.export_contract import CleanedRecord, DatasetQualityReport
from app.runner_contract import RunnerResult


def clean_runner_result(runner_result: RunnerResult) -> tuple[list[CleanedRecord], DatasetQualityReport]:
    quality = DatasetQualityReport(input_records=len(runner_result.raw_records))
    cleaned_records: list[CleanedRecord] = []

    seen_fingerprints: set[str] = set()

    for raw_record in runner_result.raw_records:
        cleaned_data: dict = {}

        for key, value in raw_record.data.items():
            key_lower = str(key).lower()

            value = clean_text(value)
            if value != raw_record.data.get(key):
                quality.cleaned_text_fields += 1

            if key_lower in URL_FIELD_NAMES:
                new_value = normalize_url(value)
                if new_value != value:
                    quality.normalized_url_fields += 1
                value = new_value

            if key_lower in PRICE_FIELD_NAMES:
                new_value, changed = normalize_price(value)
                if changed:
                    quality.normalized_price_fields += 1
                value = new_value

            cleaned_data[key] = value

        if is_effectively_empty_record(cleaned_data):
            quality.dropped_empty_records += 1
            continue

        fingerprint = build_record_fingerprint(cleaned_data)
        if fingerprint in seen_fingerprints:
            quality.dropped_duplicate_records += 1
            continue
        seen_fingerprints.add(fingerprint)

        cleaned_records.append(
            CleanedRecord(
                data=cleaned_data,
                source_url=raw_record.source_url,
                detail_url=raw_record.detail_url,
            )
        )

    quality.output_records = len(cleaned_records)

    if quality.output_records == 0:
        quality.warnings.append("Cleaner produced zero output records.")

    if quality.dropped_duplicate_records > 0:
        quality.warnings.append(
            f"Dropped {quality.dropped_duplicate_records} duplicate record(s)."
        )

    if quality.dropped_empty_records > 0:
        quality.warnings.append(
            f"Dropped {quality.dropped_empty_records} empty record(s)."
        )

    return cleaned_records, quality