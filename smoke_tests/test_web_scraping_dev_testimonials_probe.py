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
async def test_web_scraping_dev_testimonials_probe() -> None:
    orchestrator = Orchestrator()

    request = EvaluateRequest(
        task_text="Scrape testimonial text from testimonials page",
        targets=["https://web-scraping.dev/testimonials"],
        desired_fields=["text"],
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
        f"errors={runner_result.errors[:8]}"
    )
    assert cleaning_result.status in {"ok", "partial"}, (
        f"cleaning_result.status={cleaning_result.status}, "
        f"errors={cleaning_result.errors[:8]}"
    )

    assert runner_result.stats.records_extracted > 0, "Expected records_extracted > 0"
    assert cleaning_result.quality_report.output_records > 0, "Expected output_records > 0"

    preview = cleaning_result.export_bundle.records[:5]
    assert preview, "Expected at least one cleaned record"

    texts = [r.get("text") for r in cleaning_result.export_bundle.records if r.get("text")]
    assert texts, f"Expected at least some records with text. preview={preview}"

    notes_blob = " | ".join(str(note) for note in (build_result.config.notes or []))

    # Probe expectations: we want to see whether current architecture can reach same-domain API here.
    assert (
        "/api/testimonials" in notes_blob
        or build_result.config.api_extraction_plan is not None
        or build_result.config.runtime_mode in {"browser", "hybrid", "api"}
    ), f"Unexpected no-signal outcome. notes={build_result.config.notes[-20:]}"