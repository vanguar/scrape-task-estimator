from __future__ import annotations

import pytest

from app.orchestrator import Orchestrator
from app.schemas import EvaluateRequest


pytestmark = [
    pytest.mark.external,
    pytest.mark.asyncio,
]


@pytest.mark.slow_external
@pytest.mark.timeout(240)
async def test_books_toscrape_long_text_pipeline_smoke() -> None:
    orchestrator = Orchestrator()

    request = EvaluateRequest(
        task_text="Scrape product title, price, url and description from product listing pages",
        targets=["https://books.toscrape.com/"],
        desired_fields=["title", "price", "url", "description"],
        output_format="json",
    )

    evaluation, exploration, build_result, strategy_decision, runner_result, cleaning_result, _stage_timings = (
        await orchestrator.run_full_pipeline(request)
    )

    assert evaluation["task_analysis"]["task_type"] == "ecommerce_scraping"
    assert runner_result.status in {"ok", "partial"}
    assert cleaning_result.status in {"ok", "partial"}

    assert cleaning_result.quality_report.output_records > 0
    assert runner_result.stats.records_extracted > 0

    preview = cleaning_result.export_bundle.records[:5]
    assert preview, "Expected at least one cleaned record"

    first = preview[0]
    assert first.get("title"), "title should be present"
    assert first.get("price"), "price should be present"
    assert first.get("url"), "url should be present"

    descriptions = [
        record.get("description")
        for record in cleaning_result.export_bundle.records
        if record.get("description")
    ]
    assert descriptions, "Expected at least one non-empty description"

    strong_descriptions = [text for text in descriptions if len(str(text).strip()) >= 40]
    assert strong_descriptions, "Expected at least one meaningful long-text description"


@pytest.mark.slow_external
@pytest.mark.timeout(180)
async def test_quotes_toscrape_js_mixed_html_xhr_smoke() -> None:
    orchestrator = Orchestrator()

    request = EvaluateRequest(
        task_text="Scrape quote text and author from JS site",
        targets=["https://quotes.toscrape.com/js/"],
        desired_fields=["title", "description"],
        output_format="json",
    )

    evaluation, exploration, build_result, strategy_decision, runner_result, cleaning_result, _stage_timings = (
        await orchestrator.run_full_pipeline(request)
    )

    assert evaluation["task_analysis"]["task_type"] == "generic_web_scraping"
    assert runner_result.status in {"ok", "partial"}
    assert cleaning_result.status in {"ok", "partial"}

    assert cleaning_result.quality_report.output_records > 0
    assert runner_result.stats.records_extracted > 0

    plan = build_result.config.api_extraction_plan
    assert plan is not None, (
        "Expected discovered API plan for quotes mixed case. "
        f"notes={build_result.config.notes[-10:]}"
    )

    assert "/api/quotes" in str(plan.endpoint_url), (
        f"Expected /api/quotes endpoint, got {plan.endpoint_url!r}"
    )
    assert plan.records_path == "quotes", (
        f"Expected records_path='quotes', got {plan.records_path!r}"
    )

    # Final truth after enrich + strategy + possible adaptive flow
    assert build_result.config.runtime_mode == "api", (
        f"Expected final runtime_mode='api', got {build_result.config.runtime_mode!r}. "
        f"notes={build_result.config.notes[-10:]}"
    )

    # For this canonical case strategy should also choose API directly
    assert strategy_decision is not None
    assert strategy_decision.chosen_runtime_mode == "api", (
        f"Expected strategy chosen_runtime_mode='api', got "
        f"{strategy_decision.chosen_runtime_mode!r}. "
        f"reason={strategy_decision.reason}"
    )

    notes_blob = " | ".join(str(note) for note in (build_result.config.notes or []))
    assert "API discovery best candidate:" in notes_blob, (
        f"Expected best-candidate note in config.notes. notes={build_result.config.notes[-10:]}"
    )
    assert "/api/quotes" in notes_blob, (
        f"Expected /api/quotes to appear in notes. notes={build_result.config.notes[-10:]}"
    )

    preview = cleaning_result.export_bundle.records[:5]
    assert preview, "Expected at least one cleaned record"

    first = preview[0]
    assert first.get("title"), f"title should be present, got: {first}"
    assert first.get("description"), f"description should be present, got: {first}"

@pytest.mark.slow_external
@pytest.mark.timeout(180)
async def test_quotes_toscrape_js_adaptive_runtime_smoke() -> None:
    orchestrator = Orchestrator()

    request = EvaluateRequest(
        task_text="Scrape quote text, author and url from JS site",
        targets=["https://quotes.toscrape.com/js/"],
        desired_fields=["title", "description", "url"],
        output_format="json",
    )

    evaluation, exploration, build_result, strategy_decision, runner_result, cleaning_result, _stage_timings = (
        await orchestrator.run_full_pipeline(request)
    )

    assert evaluation["task_analysis"]["task_type"] == "generic_web_scraping"
    assert runner_result.status in {"ok", "partial"}
    assert cleaning_result.status in {"ok", "partial"}

    assert cleaning_result.quality_report.output_records > 0
    assert runner_result.stats.records_extracted > 0

    preview = cleaning_result.export_bundle.records[:5]
    assert preview, "Expected at least one cleaned record"

    first = preview[0]
    assert first.get("title"), "quote text should be present"
    assert first.get("description"), "author/description should be present"

    chosen_runtime = strategy_decision.chosen_runtime_mode if strategy_decision else None
    assert chosen_runtime in {"http", "browser", "hybrid", "api"}

    final_runtime = build_result.config.runtime_mode
    assert final_runtime in {"http", "browser", "hybrid", "api"}

    assert build_result.config.api_extraction_plan is not None
    assert "/api/quotes" in str(build_result.config.api_extraction_plan.endpoint_url)


@pytest.mark.fast_external
@pytest.mark.timeout(90)
async def test_dummyjson_products_api_smoke() -> None:
    orchestrator = Orchestrator()

    request = EvaluateRequest(
        task_text="Scrape product title, price, url and description from product API",
        targets=["https://dummyjson.com/products"],
        desired_fields=["title", "price", "url", "description"],
        output_format="json",
    )

    evaluation, exploration, build_result, strategy_decision, runner_result, cleaning_result, _stage_timings = (
        await orchestrator.run_full_pipeline(request)
    )

    assert evaluation["task_analysis"]["task_type"] == "ecommerce_scraping"
    assert runner_result.status in {"ok", "partial"}
    assert cleaning_result.status in {"ok", "partial"}

    assert cleaning_result.quality_report.output_records > 0
    assert runner_result.stats.records_extracted > 0

    preview = cleaning_result.export_bundle.records[:5]
    assert preview, "Expected at least one cleaned record"

    first = preview[0]
    assert first.get("title"), "title should be present"
    assert first.get("price") is not None, "price should be present"
    assert first.get("description"), "description should be present"

    chosen_runtime = strategy_decision.chosen_runtime_mode if strategy_decision else None
    assert chosen_runtime in {"api", "http", "hybrid", "browser"}

@pytest.mark.fast_external
@pytest.mark.timeout(120)
async def test_dummyjson_users_nested_api_smoke() -> None:
    orchestrator = Orchestrator()

    request = EvaluateRequest(
        task_text="Scrape user name, email, phone and city from users API",
        targets=["https://dummyjson.com/users"],
        desired_fields=["name", "email", "phone", "city"],
        output_format="json",
    )

    evaluation, exploration, build_result, strategy_decision, runner_result, cleaning_result, _stage_timings = (
        await orchestrator.run_full_pipeline(request)
    )

    assert runner_result.status in {"ok", "partial"}
    assert cleaning_result.status in {"ok", "partial"}

    assert cleaning_result.quality_report.output_records > 0
    assert runner_result.stats.records_extracted > 0

    assert build_result.config.api_extraction_plan is not None
    assert build_result.config.api_extraction_plan.pagination_mode == "offset_limit"
    assert build_result.config.api_extraction_plan.endpoint_url.startswith("https://dummyjson.com/users")

    preview = cleaning_result.export_bundle.records[:5]
    assert preview, "Expected at least one cleaned user record"

    first = preview[0]
    assert first.get("name"), "name should be present"
    assert first.get("email"), "email should be present"
    assert first.get("phone"), "phone should be present"
    assert first.get("city"), "city should be present"

    chosen_runtime = strategy_decision.chosen_runtime_mode if strategy_decision else None
    assert chosen_runtime in {"api", "http", "hybrid", "browser"}    

@pytest.mark.fast_external
@pytest.mark.timeout(90)
async def test_pokeapi_pokemon_api_smoke() -> None:
    orchestrator = Orchestrator()

    request = EvaluateRequest(
        task_text="Scrape pokemon name and url from Pokemon API",
        targets=["https://pokeapi.co/api/v2/pokemon"],
        desired_fields=["name", "url"],
        output_format="json",
    )

    evaluation, exploration, build_result, strategy_decision, runner_result, cleaning_result, _stage_timings = (
        await orchestrator.run_full_pipeline(request)
    )

    assert runner_result.status in {"ok", "partial"}
    assert cleaning_result.status in {"ok", "partial"}

    assert cleaning_result.quality_report.output_records > 0
    assert runner_result.stats.records_extracted > 0

    assert build_result.config.api_extraction_plan is not None
    assert "pokeapi.co/api/v2/pokemon" in str(build_result.config.api_extraction_plan.endpoint_url)

    preview = cleaning_result.export_bundle.records[:5]
    assert preview, "Expected at least one cleaned Pokemon record"

    first = preview[0]
    assert first.get("name"), f"name should be present: {first}"
    assert first.get("url"), f"url should be present: {first}"

    chosen_runtime = strategy_decision.chosen_runtime_mode if strategy_decision else None
    assert chosen_runtime in {"api", "http", "hybrid", "browser"}

    final_runtime = build_result.config.runtime_mode
    assert final_runtime in {"api", "http", "hybrid", "browser"}
    
        