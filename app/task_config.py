from __future__ import annotations

from typing import Literal
from pydantic import BaseModel


class FieldOverride(BaseModel):
    source_type: str | None = None
    selector_hints: list[str] = []
    normalization_hint: str | None = None
    required: bool | None = None


class SelectorsOverride(BaseModel):
    listing_container: str | None = None
    pagination_next: str | None = None


class ApiOverride(BaseModel):
    endpoint: str
    pagination_mode: Literal["none", "page_param", "offset_limit"] = "none"
    page_param: str | None = None
    limit_param: str | None = None
    offset_param: str | None = None
    page_start: int = 1
    page_size: int | None = None
    records_path: str | None = None
    field_maps: dict[str, str] = {}


class RuntimeOverride(BaseModel):
    mode: Literal["http", "browser", "api", "hybrid", "document"] | None = None
    max_pages: int | None = None
    polite_delay_ms: int | None = None


class TaskConfig(BaseModel):
    task_type: str | None = None
    selectors: SelectorsOverride | None = None
    field_overrides: dict[str, FieldOverride] = {}
    api: ApiOverride | None = None
    runtime: RuntimeOverride | None = None
