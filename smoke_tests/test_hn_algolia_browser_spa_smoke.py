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
async def test_hn_algolia_browser_rendered_spa_smoke() -> None:
    orchestrator = Orchestrator()

    request = EvaluateRequest(
        task_text="Scrape story title, url and author from Hacker News front page",
        targets=["https://hn.algolia.com/"],
        desired_fields=["title", "url", "author"],
        output_format="json",
    )

    (
        evaluation,
        exploration,
        build_result,
        strategy_decision,
        runner_result,
        cleaning_result,
        _stage_timings,
    ) = await orchestrator.run_full_pipeline(request)

    assert evaluation["task_analysis"]["task_type"] == "generic_web_scraping"

    assert runner_result.status in {"ok", "partial"}, (
        f"runner_result.status={runner_result.status}, "
        f"errors={runner_result.errors[:5]}"
    )
    assert cleaning_result.status in {"ok", "partial"}, (
        f"cleaning_result.status={cleaning_result.status}, "
        f"errors={cleaning_result.errors[:5]}"
    )

    assert runner_result.stats.records_extracted > 0, "Expected records_extracted > 0"
    assert cleaning_result.quality_report.output_records > 0, "Expected output_records > 0"

    final_runtime = build_result.config.runtime_mode
    assert final_runtime in {"browser", "hybrid"}, (
        f"Expected browser|hybrid runtime, got {final_runtime!r}. "
        f"notes={build_result.config.notes[-12:]}"
    )

    assert strategy_decision is not None
    assert strategy_decision.chosen_runtime_mode in {"browser", "hybrid"}, (
        f"Expected strategy browser|hybrid, got "
        f"{strategy_decision.chosen_runtime_mode!r}. "
        f"reason={strategy_decision.reason}"
    )

    preview = cleaning_result.export_bundle.records[:5]
    assert preview, "Expected at least one cleaned record"

    titles = [r.get("title") for r in cleaning_result.export_bundle.records if r.get("title")]
    assert titles, f"Expected at least some records with title. preview={preview}"

    urls = [r.get("url") for r in cleaning_result.export_bundle.records if r.get("url")]
    assert urls, "Expected at least some records with a url field"
