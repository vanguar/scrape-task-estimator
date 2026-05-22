from __future__ import annotations

from app.schemas import TargetProbeResult
from app.schemas_explorer import PaginationType


def detect_pagination_type(probe: TargetProbeResult) -> PaginationType:
    if not probe.has_pagination_hint:
        return "none"

    title = (probe.title or "").lower()
    signals = " ".join(probe.detected_signals or []).lower()
    url = (probe.final_url or probe.url or "").lower()

    if "page=" in url:
        return "query_param"

    if "/page/" in url:
        return "path_segment"

    if "js_heavy" in signals:
        return "javascript"

    if "next" in title or "pagination_hint" in signals:
        return "next_button"

    return "unknown"