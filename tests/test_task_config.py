from __future__ import annotations

import pytest
from app.agent3_scraper_builder import Agent3ScraperBuilder
from app.task_config import ApiOverride, FieldOverride, RuntimeOverride, SelectorsOverride, TaskConfig
from app.schemas_builder import (
    FieldPlan,
    RunnerHints,
    ScraperConfig,
)


def _make_config(**kwargs) -> ScraperConfig:
    defaults = dict(
        target_domains=["example.com"],
        start_urls=["https://example.com/items"],
        runtime_mode="http",
        traversal_mode="listing_only",
        pagination_mode="unknown",
        listing_page_candidates=[],
        detail_page_candidates=[],
        api_candidates=[],
        embedded_data_candidates=[],
        desired_fields=["title", "price"],
        field_plans=[
            FieldPlan(field_name="title", source_type="listing_page", extraction_hint="h2"),
            FieldPlan(field_name="price", source_type="listing_page", extraction_hint=".price"),
        ],
        validation_rules=[],
        blockers=[],
        notes=[],
    )
    defaults.update(kwargs)
    return ScraperConfig(**defaults)


def _make_hints(**kwargs) -> RunnerHints:
    defaults = dict(
        runtime_mode="http",
        use_browser=False,
        use_api_first=False,
        max_pages_soft_limit=50,
        polite_delay_ms=1200,
    )
    defaults.update(kwargs)
    return RunnerHints(**defaults)


def _apply(config: ScraperConfig, hints: RunnerHints, task_config: TaskConfig):
    builder = Agent3ScraperBuilder()
    return builder._apply_task_config(config, hints, task_config)


# --- runtime overrides ---

def test_runtime_mode_override() -> None:
    config, hints = _apply(
        _make_config(),
        _make_hints(),
        TaskConfig(runtime=RuntimeOverride(mode="browser")),
    )
    assert config.runtime_mode == "browser"
    assert hints.runtime_mode == "browser"
    assert hints.use_browser is True
    assert hints.use_api_first is False


def test_runtime_api_mode_sets_traversal() -> None:
    config, hints = _apply(
        _make_config(),
        _make_hints(),
        TaskConfig(runtime=RuntimeOverride(mode="api")),
    )
    assert config.runtime_mode == "api"
    assert config.traversal_mode == "api_collection"
    assert hints.use_api_first is True


def test_runtime_max_pages_override() -> None:
    _, hints = _apply(
        _make_config(),
        _make_hints(max_pages_soft_limit=50),
        TaskConfig(runtime=RuntimeOverride(max_pages=7)),
    )
    assert hints.max_pages_soft_limit == 7


def test_runtime_polite_delay_override() -> None:
    _, hints = _apply(
        _make_config(),
        _make_hints(polite_delay_ms=1200),
        TaskConfig(runtime=RuntimeOverride(polite_delay_ms=3000)),
    )
    assert hints.polite_delay_ms == 3000


# --- api override ---

def test_api_override_creates_extraction_plan() -> None:
    config, hints = _apply(
        _make_config(),
        _make_hints(),
        TaskConfig(
            api=ApiOverride(
                endpoint="https://example.com/api/items",
                pagination_mode="page_param",
                page_param="page",
                records_path="results",
                field_maps={"title": "name", "price": "amount"},
            )
        ),
    )
    plan = config.api_extraction_plan
    assert plan is not None
    assert plan.endpoint_url == "https://example.com/api/items"
    assert plan.pagination_mode == "page_param"
    assert plan.records_path == "results"
    maps = {m.field_name: m.source_key for m in plan.field_maps}
    assert maps["title"] == "name"
    assert maps["price"] == "amount"


def test_api_override_forces_api_runtime() -> None:
    config, hints = _apply(
        _make_config(runtime_mode="http"),
        _make_hints(runtime_mode="http"),
        TaskConfig(api=ApiOverride(endpoint="https://example.com/api/items")),
    )
    assert config.runtime_mode == "api"
    assert hints.use_api_first is True


def test_api_override_adds_endpoint_to_candidates() -> None:
    config, _ = _apply(
        _make_config(api_candidates=[]),
        _make_hints(),
        TaskConfig(api=ApiOverride(endpoint="https://example.com/api/items")),
    )
    assert "https://example.com/api/items" in config.api_candidates


# --- selectors override ---

def test_selector_listing_container_sets_plan() -> None:
    config, _ = _apply(
        _make_config(),
        _make_hints(),
        TaskConfig(selectors=SelectorsOverride(listing_container=".product-card")),
    )
    assert config.listing_selector_plan is not None
    containers = config.listing_selector_plan.container_selectors
    assert len(containers) == 1
    assert containers[0].value == ".product-card"
    assert containers[0].confidence == 1.0


def test_selector_pagination_next_sets_plan() -> None:
    config, _ = _apply(
        _make_config(),
        _make_hints(),
        TaskConfig(selectors=SelectorsOverride(pagination_next="a.next-page")),
    )
    assert config.pagination_selector_plan is not None
    assert config.pagination_selector_plan.mode == "next_button"
    sels = config.pagination_selector_plan.selectors
    assert sels[0].value == "a.next-page"


# --- field overrides ---

def test_field_override_changes_source_type() -> None:
    config, _ = _apply(
        _make_config(),
        _make_hints(),
        TaskConfig(field_overrides={"price": FieldOverride(source_type="detail_page")}),
    )
    price_plan = next(p for p in config.field_plans if p.field_name == "price")
    assert price_plan.source_type == "detail_page"


def test_field_override_prepends_selector_hints() -> None:
    config, _ = _apply(
        _make_config(),
        _make_hints(),
        TaskConfig(field_overrides={"price": FieldOverride(selector_hints=[".price-box", "[data-price]"])}),
    )
    price_plan = next(p for p in config.field_plans if p.field_name == "price")
    assert ".price-box" in price_plan.extraction_hint
    assert "[data-price]" in price_plan.extraction_hint


def test_field_override_sets_normalization_hint() -> None:
    config, _ = _apply(
        _make_config(),
        _make_hints(),
        TaskConfig(field_overrides={"price": FieldOverride(normalization_hint="strip $, keep float")}),
    )
    price_plan = next(p for p in config.field_plans if p.field_name == "price")
    assert price_plan.normalization_hint == "strip $, keep float"


def test_field_override_creates_new_field_if_missing() -> None:
    config, _ = _apply(
        _make_config(),
        _make_hints(),
        TaskConfig(field_overrides={"rating": FieldOverride(source_type="listing_page", selector_hints=[".stars"])}),
    )
    rating_plan = next((p for p in config.field_plans if p.field_name == "rating"), None)
    assert rating_plan is not None
    assert rating_plan.source_type == "listing_page"


# --- note is added ---

def test_applied_overrides_add_note() -> None:
    config, _ = _apply(
        _make_config(),
        _make_hints(),
        TaskConfig(runtime=RuntimeOverride(mode="browser", max_pages=3)),
    )
    assert any("task_config applied" in note for note in config.notes)


# --- no-op when task_config is empty ---

def test_empty_task_config_changes_nothing() -> None:
    original_mode = "http"
    config, hints = _apply(
        _make_config(runtime_mode=original_mode),
        _make_hints(runtime_mode=original_mode),
        TaskConfig(),
    )
    assert config.runtime_mode == original_mode
    assert config.api_extraction_plan is None
    assert not any("task_config applied" in note for note in config.notes)
