from __future__ import annotations

import pytest

from app.orchestrator import Orchestrator
from app.schemas import EvaluateRequest


pytestmark = [
    pytest.mark.external,
    pytest.mark.asyncio,
]


@pytest.mark.fast_external
@pytest.mark.timeout(120)
async def test_rickandmorty_characters_mixed_html_xhr_smoke() -> None:
    """
    Mixed HTML + XHR smoke case.

    Target: https://rickandmortyapi.com/
    Why it qualifies:
    - root URL serves HTML (Next.js SPA with __NEXT_DATA__)
    - real data comes from same-domain API: /api/character
    - API returns { info: {count, pages, next, prev}, results: [...] }
    - page param pagination
    - no auth, no POST, no Referer-lock
    - stable public API, 10 000 req/day limit

    What we verify:
    - pipeline discovers /api/character endpoint (via heuristic or browser-network)
    - records_path resolves to "results"
    - runtime ends up in "api"
    - actual records are extracted and cleaned
    """
    orchestrator = Orchestrator()

    request = EvaluateRequest(
        task_text="Scrape character name and url from characters page",
        targets=["https://rickandmortyapi.com/"],
        desired_fields=["name", "url"],
        output_format="json",
    )

    evaluation, exploration, build_result, strategy_decision, runner_result, cleaning_result, _stage_timings = (
        await orchestrator.run_full_pipeline(request)
    )

    # --- basic pipeline health ---
    assert runner_result.status in {"ok", "partial"}
    assert cleaning_result.status in {"ok", "partial"}
    assert runner_result.stats.records_extracted > 0
    assert cleaning_result.quality_report.output_records > 0

    # --- API discovery assertions ---
    plan = build_result.config.api_extraction_plan
    assert plan is not None, (
        "Expected api_extraction_plan for rickandmortyapi mixed case. "
        f"notes={build_result.config.notes[-10:]}"
    )

    assert "/api/character" in str(plan.endpoint_url), (
        f"Expected /api/character endpoint, got {plan.endpoint_url!r}"
    )
    assert plan.records_path == "results", (
        f"Expected records_path='results', got {plan.records_path!r}"
    )

    # --- runtime should be api after discovery ---
    assert build_result.config.runtime_mode == "api", (
        f"Expected final runtime_mode='api', got {build_result.config.runtime_mode!r}. "
        f"notes={build_result.config.notes[-10:]}"
    )

    # --- strategy should pick api ---
    assert strategy_decision is not None
    assert strategy_decision.chosen_runtime_mode == "api", (
        f"Expected strategy chosen_runtime_mode='api', got "
        f"{strategy_decision.chosen_runtime_mode!r}. "
        f"reason={strategy_decision.reason}"
    )

    # --- discovery note should be present ---
    notes_blob = " | ".join(str(note) for note in (build_result.config.notes or []))
    assert "API discovery best candidate:" in notes_blob or "api" in notes_blob.lower(), (
        f"Expected API discovery note. notes={build_result.config.notes[-10:]}"
    )
    assert "/api/character" in notes_blob, (
        f"Expected /api/character in notes. notes={build_result.config.notes[-10:]}"
    )

    # --- actual records quality ---
    preview = cleaning_result.export_bundle.records[:5]
    assert preview, "Expected at least one cleaned record"

    first = preview[0]
    assert first.get("name"), f"name should be present, got: {first}"
    assert first.get("url"), f"url should be present, got: {first}"

    budget_notes = [
        str(note) for note in build_result.config.notes
        if str(note).startswith("Budget hits:")
    ]
    assert budget_notes, (
        f"Expected Budget hits note in config.notes, got: "
        f"{build_result.config.notes[-10:]}"
    )

    budget_note = budget_notes[-1]
    assert "max_output_records=hit(500)" in budget_note, budget_note