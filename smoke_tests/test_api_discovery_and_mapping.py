from __future__ import annotations

from app.agent3_api_enricher import Agent3ApiEnricher
from app.agent3_scraper_builder import Agent3ScraperBuilder
from app.cleaner.normalizers import build_record_fingerprint
from app.explorer.api_discovery_contract import ApiDiscoveryCandidate
from app.explorer.api_discovery_engine import _prune_noisy_results
from app.runner.api_runner import _pick_field_value
from app.schemas_builder import (
    ApiExtractionPlan,
    ApiFieldMap,
    RunnerHints,
    ScraperBuildResult,
    ScraperConfig,
)
from app.strategy_validator import StrategyValidator
import pytest


def test_semantic_mapping_prefers_quote_text_and_author() -> None:
    enricher = Agent3ApiEnricher()

    field_maps = enricher._build_field_maps(
        desired_fields=["title", "description"],
        sample_keys=["text", "author", "tags"],
        task_text="Scrape quote text and author",
    )

    mapping = {item.field_name: item.source_key for item in field_maps}
    assert mapping["title"] == "text"
    assert mapping["description"] == "author"


def test_semantic_mapping_does_not_steal_author_when_author_field_is_explicit() -> None:
    enricher = Agent3ApiEnricher()

    field_maps = enricher._build_field_maps(
        desired_fields=["title", "description", "author"],
        sample_keys=["title", "text", "author"],
        task_text="Scrape article title, author and description",
    )

    mapping = {item.field_name: item.source_key for item in field_maps}
    assert mapping["author"] == "author"
    assert mapping["description"] != "author"


def test_prune_failed_heuristic_candidates_when_strong_records_api_exists() -> None:
    strong = ApiDiscoveryCandidate(
        url="https://example.com/api/items?page=1",
        source="heuristic_guess",
        score=22,
        looks_like_json=True,
        looks_like_records_api=True,
        sample_keys=["title", "price"],
        status_code=200,
    )
    noisy = ApiDiscoveryCandidate(
        url="https://example.com/api/item?page=1",
        source="heuristic_guess",
        score=-1,
        looks_like_json=False,
        looks_like_records_api=False,
        status_code=404,
        notes=["http_404"],
    )
    js_bundle = ApiDiscoveryCandidate(
        url="https://example.com/static/app.js",
        source="js_bundle",
        score=2,
        looks_like_json=False,
        looks_like_records_api=False,
        status_code=200,
    )

    cleaned = _prune_noisy_results([strong, noisy, js_bundle])
    urls = {item.url for item in cleaned}

    assert strong.url in urls
    assert js_bundle.url in urls
    assert noisy.url not in urls


def test_api_enricher_skips_discovery_when_strong_api_plan_already_exists() -> None:
    config = ScraperConfig(
        target_domains=["dummyjson.com"],
        start_urls=["https://dummyjson.com/products"],
        runtime_mode="api",
        traversal_mode="api_collection",
        pagination_mode="none",
        api_candidates=["https://dummyjson.com/products"],
        desired_fields=["title", "price", "url", "description"],
        field_plans=[],
        validation_rules=[],
        blockers=[],
        notes=[],
        api_extraction_plan=ApiExtractionPlan(
            endpoint_url="https://dummyjson.com/products",
            records_path="products",
            pagination_mode="none",
            field_maps=[
                ApiFieldMap(field_name="title", source_key="title"),
            ],
        ),
    )
    build_result = ScraperBuildResult(
        config=config,
        runner_hints=RunnerHints(runtime_mode="api", use_api_first=True),
        build_confidence="high",
        builder_summary="ok",
        warnings=[],
    )

    enricher = Agent3ApiEnricher()
    assert enricher._has_strong_existing_api_plan(build_result.config) is True


def test_builder_maps_dummyjson_users_nested_fields() -> None:
    builder = Agent3ScraperBuilder()

    field_maps = builder._build_api_field_maps(
        ["name", "email", "phone", "city"],
        endpoint_url="https://dummyjson.com/users",
    )

    mapping = {item.field_name: item.source_key for item in field_maps}
    assert mapping["name"] == "firstName"
    assert mapping["email"] == "email"
    assert mapping["phone"] == "phone"
    assert mapping["city"] == "address.city"


def test_extract_records_from_payload_supports_users_key() -> None:
    from app.runner.api_runner import _extract_records_from_payload

    payload = {
        "users": [
            {"id": 1, "firstName": "John", "email": "john@example.com"},
            {"id": 2, "firstName": "Jane", "email": "jane@example.com"},
        ],
        "total": 2,
        "skip": 0,
        "limit": 30,
    }

    records = _extract_records_from_payload(payload, records_path=None)
    assert len(records) == 2
    assert records[0]["firstName"] == "John"


def test_dummyjson_users_name_is_combined_from_first_and_last_name() -> None:
    record = {
        "id": 1,
        "firstName": "Emily",
        "lastName": "Johnson",
        "email": "emily@example.com",
        "phone": "+1 555 0101",
        "address": {"city": "Phoenix"},
    }

    value = _pick_field_value(
        record_obj=record,
        source_key="firstName",
        field_name="name",
        endpoint_url="https://dummyjson.com/users",
    )

    assert value == "Emily Johnson"


def test_record_fingerprint_prefers_email_and_phone_for_lead_like_records() -> None:
    record_a = {
        "name": "John",
        "email": "john1@example.com",
        "phone": "+1 111 111",
        "city": "Berlin",
    }
    record_b = {
        "name": "John",
        "email": "john2@example.com",
        "phone": "+1 222 222",
        "city": "Berlin",
    }

    fp_a = build_record_fingerprint(record_a)
    fp_b = build_record_fingerprint(record_b)

    assert fp_a != fp_b


def test_infer_records_path_from_nested_payload() -> None:
    from app.runner.api_runner import _infer_records_path_from_payload

    payload = {
        "status": "ok",
        "data": {
            "users": [
                {"id": 1, "firstName": "John"},
                {"id": 2, "firstName": "Jane"},
            ]
        },
    }

    path = _infer_records_path_from_payload(payload)
    assert path == "data.users"


def test_extract_records_from_payload_supports_nested_data_users_path() -> None:
    from app.runner.api_runner import _extract_records_from_payload

    payload = {
        "status": "ok",
        "data": {
            "users": [
                {"id": 1, "firstName": "John"},
                {"id": 2, "firstName": "Jane"},
            ]
        },
    }

    records = _extract_records_from_payload(payload, records_path=None)
    assert len(records) == 2
    assert records[0]["firstName"] == "John"


def test_strategy_validator_treats_generic_api_plan_as_strong_without_url_hardcode() -> None:
    validator = StrategyValidator()

    config = ScraperConfig(
        target_domains=["example.com"],
        start_urls=["https://example.com/customers"],
        runtime_mode="api",
        traversal_mode="api_collection",
        pagination_mode="none",
        api_candidates=["https://example.com/customers"],
        desired_fields=["name", "email"],
        field_plans=[],
        validation_rules=[],
        blockers=[],
        notes=[],
        api_extraction_plan=ApiExtractionPlan(
            endpoint_url="https://example.com/customers",
            records_path="data.customers",
            pagination_mode="offset_limit",
            field_maps=[
                ApiFieldMap(field_name="name", source_key="full_name"),
                ApiFieldMap(field_name="email", source_key="email"),
            ],
        ),
    )

    build_result = ScraperBuildResult(
        config=config,
        runner_hints=RunnerHints(runtime_mode="api", use_api_first=True),
        build_confidence="high",
        builder_summary="ok",
        warnings=[],
    )

    assert validator._is_strong_api_first_case(build_result) is True


@pytest.mark.asyncio
async def test_api_enricher_promotes_browser_network_json_candidate_for_hybrid_runtime(monkeypatch) -> None:
    config = ScraperConfig(
        target_domains=["example.com"],
        start_urls=["https://example.com/app"],
        runtime_mode="hybrid",
        traversal_mode="listing_only",
        pagination_mode="none",
        api_candidates=[],
        desired_fields=["title", "description"],
        field_plans=[],
        validation_rules=[],
        blockers=["js_rendering_required"],
        notes=["js-heavy target", "Semantic task brief: Scrape quote text and author"],
        api_extraction_plan=None,
    )
    build_result = ScraperBuildResult(
        config=config,
        runner_hints=RunnerHints(runtime_mode="hybrid", use_api_first=False, use_browser=True),
        build_confidence="high",
        builder_summary="ok",
        warnings=[],
    )

    enricher = Agent3ApiEnricher()

    async def fake_fetch_text(self, url, retries=1, retry_delay_seconds=0.5):
        return 200, "https://example.com/app", "<html><body><div id='app'></div></body></html>"

    async def fake_discover_api_candidates(final_url, html, limit=8):
        return []

    async def fake_browser_discovery(final_url, limit=8):
        return [
            ApiDiscoveryCandidate(
                url="https://example.com/api/quotes?page=1",
                source="browser_network",
                score=25,
                content_type="application/json",
                status_code=200,
                looks_like_json=True,
                looks_like_records_api=True,
                sample_keys=["text", "author"],
                pagination_hints=["page"],
                notes=["records_key=results", "browser_resource_type=xhr"],
            )
        ]

    monkeypatch.setattr("app.agent3_api_enricher.RunnerHttpClient.fetch_text", fake_fetch_text)
    monkeypatch.setattr("app.agent3_api_enricher.discover_api_candidates", fake_discover_api_candidates)
    monkeypatch.setattr(enricher, "_discover_browser_network_candidates", fake_browser_discovery)

    result = await enricher.enrich(build_result)

    assert result.config.runtime_mode == "api"
    assert result.runner_hints.runtime_mode == "api"
    assert result.runner_hints.use_api_first is True
    assert result.runner_hints.use_browser is False

    assert result.config.api_extraction_plan is not None
    assert result.config.api_extraction_plan.endpoint_url == "https://example.com/api/quotes?page=1"
    assert result.config.api_extraction_plan.records_path == "results"
    assert result.config.api_extraction_plan.pagination_mode == "page_param"


def test_infer_records_path_from_top_level_data_list() -> None:
    from app.runner.api_runner import _infer_records_path_from_payload

    payload = {
        "page": 1,
        "per_page": 6,
        "total": 12,
        "total_pages": 2,
        "data": [
            {"id": 1, "email": "alice@example.com", "first_name": "Alice", "last_name": "Smith"},
            {"id": 2, "email": "bob@example.com", "first_name": "Bob", "last_name": "Jones"},
        ],
    }

    path = _infer_records_path_from_payload(payload)
    assert path == "data"


def test_pick_field_value_composes_name_from_snake_case_first_last() -> None:
    record = {
        "id": 7,
        "first_name": "Alice",
        "last_name": "Smith",
        "email": "alice@example.com",
    }

    value = _pick_field_value(
        record_obj=record,
        source_key="first_name",
        field_name="name",
        endpoint_url="https://api.example.com/users",
    )

    assert value == "Alice Smith"


@pytest.mark.asyncio
async def test_enrich_does_not_promote_embedded_json_when_real_api_candidate_exists(monkeypatch) -> None:
    config = ScraperConfig(
        target_domains=["example.com"],
        start_urls=["https://example.com/app"],
        runtime_mode="http",
        traversal_mode="listing_only",
        pagination_mode="none",
        api_candidates=[],
        desired_fields=["title", "description"],
        field_plans=[],
        validation_rules=[],
        blockers=[],
        notes=["Semantic task brief: Scrape quote text and author"],
        api_extraction_plan=None,
    )
    build_result = ScraperBuildResult(
        config=config,
        runner_hints=RunnerHints(runtime_mode="http", use_api_first=False, use_browser=False),
        build_confidence="high",
        builder_summary="ok",
        warnings=[],
    )

    enricher = Agent3ApiEnricher()

    html = """
    <html>
      <body>
        <script>
          window.__INITIAL_STATE__ = {
            "records": [
              {"text": "Quote 1", "author": "Author 1"},
              {"text": "Quote 2", "author": "Author 2"},
              {"text": "Quote 3", "author": "Author 3"},
              {"text": "Quote 4", "author": "Author 4"}
            ]
          };
        </script>
      </body>
    </html>
    """.strip()

    async def fake_fetch_text(self, url, retries=1, retry_delay_seconds=0.5):
        return 200, "https://example.com/app", html

    async def fake_discover_api_candidates(final_url, html, limit=8):
        return [
            ApiDiscoveryCandidate(
                url="https://example.com/api/quotes?page=1",
                source="heuristic_guess",
                score=30.5,
                content_type="application/json",
                status_code=200,
                looks_like_json=True,
                looks_like_records_api=True,
                sample_keys=["text", "author"],
                pagination_hints=["page", "has_next"],
                notes=["records_key=quotes"],
            )
        ]

    monkeypatch.setattr("app.agent3_api_enricher.RunnerHttpClient.fetch_text", fake_fetch_text)
    monkeypatch.setattr("app.agent3_api_enricher.discover_api_candidates", fake_discover_api_candidates)

    result = await enricher.enrich(build_result)

    assert result.config.runtime_mode == "api"
    assert result.runner_hints.runtime_mode == "api"
    assert result.runner_hints.use_api_first is True
    assert result.runner_hints.use_browser is False
    assert result.config.api_extraction_plan is not None
    assert result.config.api_extraction_plan.endpoint_url == "https://example.com/api/quotes?page=1"
    assert result.config.api_extraction_plan.records_path == "quotes"
    assert result.config.api_extraction_plan.endpoint_url != "embedded_json"


def test_collect_pagination_hints_finds_nested_info_pages() -> None:
    from app.explorer.api_discovery_engine import _collect_pagination_hints

    payload = {
        "info": {
            "count": 826,
            "pages": 42,
            "next": "https://rickandmortyapi.com/api/character?page=2",
            "prev": None,
        },
        "results": [
            {"id": 1, "name": "Rick Sanchez"},
            {"id": 2, "name": "Morty Smith"},
        ],
    }

    hints = _collect_pagination_hints("https://rickandmortyapi.com/api/character", payload)
    assert "pages" in hints, f"Expected 'pages' in hints, got {hints}"
    assert "next" in hints, f"Expected 'next' in hints, got {hints}"


def test_collect_pagination_hints_finds_nested_meta_pagination() -> None:
    from app.explorer.api_discovery_engine import _collect_pagination_hints

    payload = {
        "meta": {
            "page": 1,
            "total_pages": 10,
            "has_next": True,
        },
        "data": [{"id": 1}],
    }

    hints = _collect_pagination_hints("https://api.example.com/items", payload)
    assert "page" in hints
    assert "total_pages" in hints
    assert "has_next" in hints


def test_collect_pagination_hints_still_works_for_top_level_keys() -> None:
    from app.explorer.api_discovery_engine import _collect_pagination_hints

    payload = {
        "page": 1,
        "has_next": True,
        "quotes": [{"text": "hello"}],
    }

    hints = _collect_pagination_hints("https://quotes.toscrape.com/api/quotes?page=1", payload)
    assert "page" in hints
    assert "has_next" in hints


def test_collect_pagination_hints_finds_nested_info_pages() -> None:
    from app.explorer.api_discovery_engine import _collect_pagination_hints

    payload = {
        "info": {
            "count": 826,
            "pages": 42,
            "next": "https://rickandmortyapi.com/api/character?page=2",
            "prev": None,
        },
        "results": [
            {"id": 1, "name": "Rick Sanchez"},
            {"id": 2, "name": "Morty Smith"},
        ],
    }

    hints = _collect_pagination_hints("https://rickandmortyapi.com/api/character", payload)
    assert "pages" in hints, f"Expected 'pages' in hints, got {hints}"
    assert "next" in hints, f"Expected 'next' in hints, got {hints}"


def test_collect_pagination_hints_finds_nested_meta_pagination() -> None:
    from app.explorer.api_discovery_engine import _collect_pagination_hints

    payload = {
        "meta": {
            "page": 1,
            "total_pages": 10,
            "has_next": True,
        },
        "data": [{"id": 1}],
    }

    hints = _collect_pagination_hints("https://api.example.com/items", payload)
    assert "page" in hints
    assert "total_pages" in hints
    assert "has_next" in hints


def test_collect_pagination_hints_still_works_for_top_level_keys() -> None:
    from app.explorer.api_discovery_engine import _collect_pagination_hints

    payload = {
        "page": 1,
        "has_next": True,
        "quotes": [{"text": "hello"}],
    }

    hints = _collect_pagination_hints("https://quotes.toscrape.com/api/quotes?page=1", payload)
    assert "page" in hints
    assert "has_next" in hints


def test_collect_pagination_hints_finds_nested_info_pages() -> None:
    """
    rickandmortyapi-style payload: pagination metadata is nested under "info".
    _collect_pagination_hints must detect pages/next inside info wrapper.
    """
    from app.explorer.api_discovery_engine import _collect_pagination_hints

    payload = {
        "info": {
            "count": 826,
            "pages": 42,
            "next": "https://rickandmortyapi.com/api/character?page=2",
            "prev": None,
        },
        "results": [
            {"id": 1, "name": "Rick Sanchez"},
            {"id": 2, "name": "Morty Smith"},
        ],
    }

    hints = _collect_pagination_hints("https://rickandmortyapi.com/api/character", payload)
    assert "pages" in hints, f"Expected 'pages' in hints, got {hints}"
    assert "next" in hints, f"Expected 'next' in hints, got {hints}"


def test_collect_pagination_hints_finds_nested_meta_pagination() -> None:
    """
    Generic meta-wrapper pattern: { meta: { page: 1, total_pages: 5 }, data: [...] }
    """
    from app.explorer.api_discovery_engine import _collect_pagination_hints

    payload = {
        "meta": {
            "page": 1,
            "total_pages": 10,
            "has_next": True,
        },
        "data": [{"id": 1}],
    }

    hints = _collect_pagination_hints("https://api.example.com/items", payload)
    assert "page" in hints
    assert "total_pages" in hints
    assert "has_next" in hints


def test_collect_pagination_hints_still_works_for_top_level_keys() -> None:
    """
    Existing behavior must not regress: top-level page/has_next still detected.
    """
    from app.explorer.api_discovery_engine import _collect_pagination_hints

    payload = {
        "page": 1,
        "has_next": True,
        "quotes": [{"text": "hello"}],
    }

    hints = _collect_pagination_hints("https://quotes.toscrape.com/api/quotes?page=1", payload)
    assert "page" in hints
    assert "has_next" in hints    

def test_collect_pagination_hints_finds_deep_nested_next_page() -> None:
    from app.explorer.api_discovery_engine import _collect_pagination_hints

    payload = {
        "data": {
            "meta": {
                "pagination": {
                    "current_page": 1,
                    "next_page": 2,
                    "per_page": 20,
                    "total_pages": 10,
                }
            },
            "results": [{"id": 1, "name": "A"}],
        }
    }

    hints = _collect_pagination_hints("https://api.example.com/items", payload)
    assert "current_page" in hints
    assert "next_page" in hints
    assert "per_page" in hints
    assert "total_pages" in hints


def test_collect_pagination_hints_finds_deep_nested_cursor_hints() -> None:
    from app.explorer.api_discovery_engine import _collect_pagination_hints

    payload = {
        "response": {
            "paging": {
                "cursors": {
                    "after": "abc123",
                    "before": None,
                },
                "has_more": True,
            },
            "data": [{"id": 1, "title": "X"}],
        }
    }

    hints = _collect_pagination_hints("https://api.example.com/feed", payload)
    assert "after" in hints
    assert "before" in hints
    assert "has_more" in hints


def test_collect_pagination_hints_depth_limit_stops_at_4() -> None:
    from app.explorer.api_discovery_engine import _collect_pagination_hints

    # depth 0: info
    # depth 1: meta
    # depth 2: pagination
    # depth 3: paging
    # depth 4: page_info  -> дальше уже не должны заходить
    payload = {
        "info": {
            "meta": {
                "pagination": {
                    "paging": {
                        "page_info": {
                            "has_next": True,
                        }
                    }
                }
            }
        }
    }

    hints = _collect_pagination_hints("https://api.example.com/deep", payload)
    assert "has_next" not in hints, f"Depth limit broken, hints={hints}"



def test_collect_pagination_hints_generic_response_wrapper_gap() -> None:
    from app.explorer.api_discovery_engine import _collect_pagination_hints

    payload = {
        "response": {
            "paging": {
                "cursors": {
                    "after": "abc123",
                    "before": "zzz999",
                },
                "has_more": True,
            },
            "data": [{"id": 1, "title": "X"}],
        }
    }

    hints = _collect_pagination_hints("https://api.example.com/feed", payload)
    assert "after" in hints
    assert "before" in hints
    assert "has_more" in hints        