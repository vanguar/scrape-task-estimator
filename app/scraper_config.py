from __future__ import annotations

from app.schemas_builder import ScraperConfig


def build_empty_config() -> ScraperConfig:
    return ScraperConfig(
        target_domains=[],
        start_urls=[],
        runtime_mode="http",
        traversal_mode="manual_review",
        pagination_mode="unknown",
        listing_page_candidates=[],
        detail_page_candidates=[],
        api_candidates=[],
        embedded_data_candidates=[],
        desired_fields=[],
        field_plans=[],
        validation_rules=[],
        blockers=[],
        notes=[],
    )