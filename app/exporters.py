from __future__ import annotations

import csv
import json
from datetime import datetime, UTC
from pathlib import Path
from typing import Any

from openpyxl import Workbook

from app.export_contract import CleaningResult


EXPORT_DIR = Path("data") / "exports"


def _ensure_export_dir() -> Path:
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    return EXPORT_DIR


def _timestamp_slug() -> str:
    return datetime.now(UTC).strftime("%Y%m%d_%H%M%S_%f")


def _flatten_value(value: Any):
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return json.dumps(value, ensure_ascii=False)
    return value


def _collect_columns(records: list[dict]) -> list[str]:
    seen: list[str] = []
    seen_set = set()

    for record in records:
        for key in record.keys():
            if key not in seen_set:
                seen_set.add(key)
                seen.append(key)

    return seen


def _flatten_record(record: dict[str, Any]) -> dict[str, Any]:
    flattened: dict[str, Any] = {}

    for key, value in record.items():
        if isinstance(value, dict):
            lowered = str(key).lower()

            if lowered in {"price", "amount", "cost"}:
                flattened[f"{key}_raw"] = value.get("raw")
                flattened[f"{key}_currency"] = value.get("currency")
                flattened[f"{key}_amount"] = value.get("amount")
                continue

            for inner_key, inner_value in value.items():
                flattened[f"{key}_{inner_key}"] = _flatten_value(inner_value)
            continue

        if isinstance(value, list):
            flattened[key] = json.dumps(value, ensure_ascii=False)
            continue

        flattened[key] = value

    return flattened


def _flatten_records(records: list[dict]) -> list[dict]:
    return [_flatten_record(record) for record in records]


def export_to_json(cleaning_result: CleaningResult) -> tuple[str, str]:
    export_dir = _ensure_export_dir()
    filename = f"pipeline_export_{_timestamp_slug()}.json"
    file_path = export_dir / filename

    payload = {
        "status": cleaning_result.status,
        "summary": cleaning_result.cleaner_summary,
        "quality_report": cleaning_result.quality_report.model_dump(),
        "records": cleaning_result.export_bundle.records,
    }

    file_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return filename, str(file_path)


def export_to_csv(cleaning_result: CleaningResult) -> tuple[str, str]:
    export_dir = _ensure_export_dir()
    filename = f"pipeline_export_{_timestamp_slug()}.csv"
    file_path = export_dir / filename

    records = _flatten_records(cleaning_result.export_bundle.records)
    columns = _collect_columns(records)

    with file_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()

        for record in records:
            row = {key: _flatten_value(record.get(key)) for key in columns}
            writer.writerow(row)

    return filename, str(file_path)


def export_to_xlsx(cleaning_result: CleaningResult) -> tuple[str, str]:
    export_dir = _ensure_export_dir()
    filename = f"pipeline_export_{_timestamp_slug()}.xlsx"
    file_path = export_dir / filename

    records = _flatten_records(cleaning_result.export_bundle.records)
    columns = _collect_columns(records)

    wb = Workbook()
    ws = wb.active
    ws.title = "dataset"

    if columns:
        ws.append(columns)

    for record in records:
        row = [_flatten_value(record.get(key)) for key in columns]
        ws.append(row)

    wb.save(file_path)

    return filename, str(file_path)


def export_cleaning_result(cleaning_result: CleaningResult, output_format: str) -> tuple[str, str, str]:
    normalized = (output_format or "json").strip().lower()

    if normalized == "json":
        filename, file_path = export_to_json(cleaning_result)
        return "json", filename, file_path

    if normalized == "csv":
        filename, file_path = export_to_csv(cleaning_result)
        return "csv", filename, file_path

    if normalized in {"xlsx", "excel"}:
        filename, file_path = export_to_xlsx(cleaning_result)
        return "excel", filename, file_path

    raise ValueError(f"Unsupported export format: {output_format}")
