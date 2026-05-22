from __future__ import annotations

from app.schemas import TargetProbeResult
from app.schemas_explorer import ConfidenceLevel, SiteType


def classify_site_type(task_type: str, probe: TargetProbeResult) -> tuple[SiteType, ConfidenceLevel]:
    signals = set(probe.detected_signals or [])
    title = (probe.title or "").lower()
    content_type = (probe.content_type or "").lower()

    if task_type == "document_extraction" or any(x in content_type for x in ["pdf", "excel", "spreadsheet"]):
        return "document_repository", "high"

    if task_type == "app_scraping":
        return "app_like_site", "high"

    if task_type == "job_data_extraction":
        return "job_board", "high"

    if task_type == "lead_generation":
        if probe.has_listing_hint and probe.has_detail_page_hint:
            return "company_database", "medium"
        return "directory", "medium"

    if task_type == "directory_extraction":
        if probe.has_listing_hint and probe.has_detail_page_hint:
            return "directory", "high"
        return "company_database", "medium"

    if task_type == "ecommerce_scraping":
        return "product_catalog", "high"

    if "review" in title or "rating" in title:
        return "review_platform", "medium"

    if probe.has_table_hint and not probe.has_detail_page_hint:
        return "company_database", "medium"

    if probe.has_listing_hint and probe.has_detail_page_hint:
        if probe.item_link_count >= 20:
            return "mixed_listing_site", "medium"
        return "directory", "medium"

    if "listing_hint" in signals:
        return "mixed_listing_site", "low"

    if probe.is_probably_js_heavy and probe.internal_link_count > 10:
        return "app_like_site", "medium"

    if probe.is_html:
        return "unknown", "low"

    return "unknown", "low"