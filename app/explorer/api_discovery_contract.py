from __future__ import annotations

from pydantic import BaseModel, Field


class ApiDiscoveryCandidate(BaseModel):
    url: str
    source: str
    score: float = 0.0
    content_type: str | None = None
    status_code: int | None = None
    looks_like_json: bool = False
    looks_like_records_api: bool = False
    sample_keys: list[str] = Field(default_factory=list)
    pagination_hints: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)