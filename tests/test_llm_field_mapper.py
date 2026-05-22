from __future__ import annotations

import asyncio
import json
import sys
from types import ModuleType
from unittest.mock import AsyncMock, MagicMock


def _run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def _make_openai_sys_mock(response_text: str):
    """
    Build a fake `openai` module injected into sys.modules.
    Mirrors openai.chat.completions.create response shape.
    """
    mock_choice = MagicMock()
    mock_choice.message.content = response_text

    mock_response = MagicMock()
    mock_response.choices = [mock_choice]

    mock_completions = AsyncMock()
    mock_completions.create = AsyncMock(return_value=mock_response)

    mock_chat = MagicMock()
    mock_chat.completions = mock_completions

    mock_client = MagicMock()
    mock_client.chat = mock_chat

    mock_module = ModuleType("openai")
    mock_module.AsyncOpenAI = MagicMock(return_value=mock_client)  # type: ignore[attr-defined]

    return mock_module


def _make_openai_error_mock(exc: Exception):
    mock_completions = AsyncMock()
    mock_completions.create = AsyncMock(side_effect=exc)

    mock_chat = MagicMock()
    mock_chat.completions = mock_completions

    mock_client = MagicMock()
    mock_client.chat = mock_chat

    mock_module = ModuleType("openai")
    mock_module.AsyncOpenAI = MagicMock(return_value=mock_client)  # type: ignore[attr-defined]

    return mock_module


# --- unit tests for map_fields_with_llm ---

def test_returns_none_when_no_api_key() -> None:
    from app.llm_field_mapper import map_fields_with_llm
    assert _run(map_fields_with_llm(["title"], ["headline"], api_key="")) is None


def test_returns_none_when_no_desired_fields() -> None:
    from app.llm_field_mapper import map_fields_with_llm
    assert _run(map_fields_with_llm([], ["headline"], api_key="sk-test")) is None


def test_returns_none_when_no_sample_keys() -> None:
    from app.llm_field_mapper import map_fields_with_llm
    assert _run(map_fields_with_llm(["title"], [], api_key="sk-test")) is None


def test_successful_llm_mapping() -> None:
    from app.llm_field_mapper import map_fields_with_llm

    sys.modules["openai"] = _make_openai_sys_mock(
        json.dumps({"title": "headline", "description": "summary"})
    )
    try:
        result = _run(map_fields_with_llm(
            desired_fields=["title", "description"],
            sample_keys=["headline", "summary", "author"],
            task_text="scrape articles",
            api_key="sk-test",
        ))
    finally:
        sys.modules.pop("openai", None)

    assert result == {"title": "headline", "description": "summary"}


def test_llm_null_mapping_preserved() -> None:
    from app.llm_field_mapper import map_fields_with_llm

    sys.modules["openai"] = _make_openai_sys_mock(json.dumps({"title": "headline", "rating": None}))
    try:
        result = _run(map_fields_with_llm(
            desired_fields=["title", "rating"],
            sample_keys=["headline", "score"],
            api_key="sk-test",
        ))
    finally:
        sys.modules.pop("openai", None)

    assert result["title"] == "headline"
    assert result["rating"] is None


def test_llm_hallucinated_key_becomes_none() -> None:
    from app.llm_field_mapper import map_fields_with_llm

    sys.modules["openai"] = _make_openai_sys_mock(json.dumps({"title": "invented_key_not_in_sample"}))
    try:
        result = _run(map_fields_with_llm(
            desired_fields=["title"],
            sample_keys=["headline", "body"],
            api_key="sk-test",
        ))
    finally:
        sys.modules.pop("openai", None)

    assert result["title"] is None


def test_llm_exception_returns_none() -> None:
    from app.llm_field_mapper import map_fields_with_llm

    sys.modules["openai"] = _make_openai_error_mock(Exception("network error"))
    try:
        result = _run(map_fields_with_llm(
            desired_fields=["title"],
            sample_keys=["headline"],
            api_key="sk-test",
        ))
    finally:
        sys.modules.pop("openai", None)

    assert result is None


def test_llm_bad_json_returns_none() -> None:
    from app.llm_field_mapper import map_fields_with_llm

    sys.modules["openai"] = _make_openai_sys_mock("not json at all {{{broken")
    try:
        result = _run(map_fields_with_llm(
            desired_fields=["title"],
            sample_keys=["headline"],
            api_key="sk-test",
        ))
    finally:
        sys.modules.pop("openai", None)

    assert result is None


def test_llm_strips_markdown_fences() -> None:
    from app.llm_field_mapper import map_fields_with_llm

    sys.modules["openai"] = _make_openai_sys_mock('```json\n{"title": "headline"}\n```')
    try:
        result = _run(map_fields_with_llm(
            desired_fields=["title"],
            sample_keys=["headline"],
            api_key="sk-test",
        ))
    finally:
        sys.modules.pop("openai", None)

    assert result == {"title": "headline"}


def test_llm_case_insensitive_key_matching() -> None:
    from app.llm_field_mapper import map_fields_with_llm

    sys.modules["openai"] = _make_openai_sys_mock(json.dumps({"title": "Headline"}))
    try:
        result = _run(map_fields_with_llm(
            desired_fields=["title"],
            sample_keys=["headline"],
            api_key="sk-test",
        ))
    finally:
        sys.modules.pop("openai", None)

    assert result["title"] == "headline"


# --- unit tests for enrich_field_maps_with_llm (standalone) ---

def test_enrich_improves_self_mapped_fields() -> None:
    from app.llm_field_mapper import enrich_field_maps_with_llm
    from app.schemas_builder import ApiFieldMap

    field_maps = [
        ApiFieldMap(field_name="title", source_key="title"),            # self-mapped, not in sample → candidate
        ApiFieldMap(field_name="price", source_key="amount"),            # already mapped by heuristic
        ApiFieldMap(field_name="description", source_key="description"), # self-mapped, not in sample → candidate
    ]
    sample_keys = ["headline", "amount", "summary"]

    sys.modules["openai"] = _make_openai_sys_mock(
        json.dumps({"title": "headline", "description": "summary"})
    )
    notes: list[str] = []
    try:
        result = _run(enrich_field_maps_with_llm(
            field_maps, sample_keys, "scrape products", "sk-test", notes
        ))
    finally:
        sys.modules.pop("openai", None)

    maps = {fm.field_name: fm.source_key for fm in result}
    assert maps["title"] == "headline"
    assert maps["price"] == "amount"    # unchanged
    assert maps["description"] == "summary"
    assert any("LLM field mapping" in n for n in notes)


def test_enrich_does_not_touch_correctly_mapped_fields() -> None:
    from app.llm_field_mapper import enrich_field_maps_with_llm
    from app.schemas_builder import ApiFieldMap

    # "title" IS in sample_keys → heuristic succeeded → no LLM call
    field_maps = [ApiFieldMap(field_name="title", source_key="title")]
    sample_keys = ["title", "body"]

    notes: list[str] = []
    result = _run(enrich_field_maps_with_llm(field_maps, sample_keys, None, "sk-test", notes))

    assert result[0].source_key == "title"
    assert not any("LLM" in n for n in notes)


def test_enrich_no_api_key_returns_unchanged() -> None:
    from app.llm_field_mapper import enrich_field_maps_with_llm
    from app.schemas_builder import ApiFieldMap

    field_maps = [ApiFieldMap(field_name="author", source_key="author")]
    sample_keys = ["writer", "name"]

    notes: list[str] = []
    result = _run(enrich_field_maps_with_llm(field_maps, sample_keys, None, "", notes))

    assert result == field_maps
    assert not notes


def test_enrich_llm_failure_returns_original_maps() -> None:
    from app.llm_field_mapper import enrich_field_maps_with_llm
    from app.schemas_builder import ApiFieldMap

    field_maps = [ApiFieldMap(field_name="author", source_key="author")]
    sample_keys = ["writer"]

    sys.modules["openai"] = _make_openai_error_mock(Exception("timeout"))
    notes: list[str] = []
    try:
        result = _run(enrich_field_maps_with_llm(
            field_maps, sample_keys, None, "sk-test", notes
        ))
    finally:
        sys.modules.pop("openai", None)

    assert result == field_maps
    assert not any("LLM" in n for n in notes)
