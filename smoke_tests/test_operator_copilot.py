from __future__ import annotations

import importlib

from fastapi.testclient import TestClient

from app.operator_copilot import OperatorCopilot


def _build_request(
    *,
    task_text: str = "Scrape product title, price, url and description from product listing pages.",
    targets: list[str] | None = None,
    desired_fields: list[str] | None = None,
    output_format: str = "json",
    run_scope: str = "standard",
) -> dict:
    return {
        "task_text": task_text,
        "targets": targets or ["https://example.com/catalog"],
        "desired_fields": desired_fields or ["title", "price", "url", "description"],
        "output_format": output_format,
        "run_scope": run_scope,
    }


def _build_pipeline_result(
    *,
    status: str = "ok",
    task_type: str = "ecommerce_scraping",
    runner_status: str = "ok",
    cleaner_status: str = "ok",
    output_records: int = 10,
    avg_completeness: float = 0.9,
    rejected_low_completeness_records: int = 0,
    rejected_bad_description_records: int = 0,
    weak_description_records: int = 0,
    has_api_plan: bool = False,
    diagnostics_notes: list[str] | None = None,
    recovery_artifacts: list[dict] | None = None,
    warnings: list[str] | None = None,
    errors: list[str] | None = None,
    abort_reason: str | None = None,
    timed_out_stage: str | None = None,
    chosen_strategy: str = "html_trial",
    chosen_runtime_mode: str = "http",
    final_runtime_mode: str = "http",
) -> dict:
    return {
        "status": status,
        "pipeline_run_id": "pipe-test-001",
        "run_id": 101,
        "task_type": task_type,
        "runner_status": runner_status,
        "cleaner_status": cleaner_status,
        "final_runtime_mode": final_runtime_mode,
        "strategy_decision": {
            "chosen_strategy": chosen_strategy,
            "chosen_runtime_mode": chosen_runtime_mode,
            "reason": "test strategy decision",
            "compared": [],
        },
        "quality_report": {
            "input_records": max(output_records, 0),
            "output_records": output_records,
            "dropped_empty_records": 0,
            "dropped_duplicate_records": 0,
            "rejected_low_completeness_records": rejected_low_completeness_records,
            "rejected_bad_description_records": rejected_bad_description_records,
            "weak_description_records": weak_description_records,
            "normalized_price_fields": 0,
            "normalized_url_fields": 0,
            "cleaned_text_fields": 0,
            "average_record_completeness": avg_completeness,
            "minimum_record_completeness_threshold": 0.5,
            "warnings": [],
        },
        "stats": {
            "pages_fetched": 3,
            "listing_pages_processed": 2,
            "detail_pages_processed": 1,
            "records_extracted": max(output_records, 0),
            "errors_count": len(errors or []),
        },
        "export": {
            "format": "json",
            "filename": "test.json",
            "file_path": "data/exports/test.json",
            "preview_records": [],
        },
        "has_api_plan": has_api_plan,
        "diagnostics_notes": diagnostics_notes or [],
        "self_healing": {
            "enabled": True,
            "failure_memory_hits": 0,
            "recovery_actions": 0,
            "failure_memory_notes": [],
            "recovery_notes": [],
            "current_run_failure_kind": None,
            "current_run_recorded": False,
        },
        "warnings": warnings or [],
        "errors": errors or [],
        "recovery_artifacts": recovery_artifacts or [],
        "abort_reason": abort_reason,
        "timed_out_stage": timed_out_stage,
    }


def test_copilot_flags_zero_output_as_failure() -> None:
    copilot = OperatorCopilot()

    request_data = _build_request()
    pipeline_result = _build_pipeline_result(
        runner_status="error",
        cleaner_status="error",
        output_records=0,
        errors=["No usable records after cleaning"],
        warnings=["Dataset quality gate rejected all cleaned records."],
    )

    result = copilot.analyze_post_run(request_data, pipeline_result)

    assert result.status == "ok"
    assert result.recommended_action == "retry_after_narrowing_fields_or_reducing_scope"
    assert result.suggested_retry_payload.run_scope == "quick"
    assert any(f.title == "Zero output after cleaning" for f in result.top_findings)
    assert "did not produce a clean useful result" in result.summary.lower()


def test_copilot_recognizes_budget_hit_as_nonfatal_cap() -> None:
    copilot = OperatorCopilot()

    request_data = _build_request()
    pipeline_result = _build_pipeline_result(
        output_records=500,
        avg_completeness=0.92,
        diagnostics_notes=[
            "Budget hits: max_listing_pages=ok, max_detail_pages=ok, max_output_records=hit(500). final_runtime=api, records_extracted=500, pages_fetched=25."
        ],
        chosen_strategy="api_trial",
        chosen_runtime_mode="api",
        final_runtime_mode="api",
    )

    result = copilot.analyze_post_run(request_data, pipeline_result)

    assert result.recommended_action == "result_is_valid_but_capped_consider_full_or_split_strategy"
    assert result.suggested_ui_focus == "diagnostics"
    assert any(f.title == "Run was capped by runtime budgets" for f in result.top_findings)
    assert "capped by runtime budgets" in result.summary.lower()


def test_copilot_prefers_api_retry_when_api_plan_exists() -> None:
    copilot = OperatorCopilot()

    request_data = _build_request(
        task_text="Scrape quote text and author from API-backed page",
        targets=["https://quotes.toscrape.com/js/"],
        desired_fields=["title", "description"],
        run_scope="quick",
    )
    pipeline_result = _build_pipeline_result(
        task_type="generic_web_scraping",
        output_records=12,
        avg_completeness=0.88,
        has_api_plan=True,
        diagnostics_notes=[
            "API discovery best candidate: endpoint=https://quotes.toscrape.com/api/quotes?page=1, records_path=quotes, pagination_mode=page_param.",
            "API discovery promoted runtime_mode=api with endpoint=https://quotes.toscrape.com/api/quotes?page=1, records_path=quotes, pagination_mode=page_param.",
        ],
        chosen_strategy="api_trial",
        chosen_runtime_mode="api",
        final_runtime_mode="api",
    )

    result = copilot.analyze_post_run(request_data, pipeline_result)

    assert result.recommended_action == "prefer_api_path_for_retry"
    assert result.suggested_ui_focus == "strategy"
    assert any(f.title == "API path is available and likely preferred" for f in result.top_findings)
    assert result.suggested_retry_payload.targets == ["https://quotes.toscrape.com/js/"]
    assert result.suggested_retry_payload.run_scope == "quick"


def test_copilot_suggests_quick_scope_after_timeout() -> None:
    copilot = OperatorCopilot()

    request_data = _build_request(run_scope="standard")
    pipeline_result = _build_pipeline_result(
        status="error",
        runner_status="error",
        cleaner_status="error",
        output_records=0,
        abort_reason="Stage 'run' timed out after 60s.",
        timed_out_stage="run",
        errors=["Stage 'run' timed out after 60s."],
    )

    result = copilot.analyze_post_run(request_data, pipeline_result)

    assert result.recommended_action == "inspect_timeout_and_retry_with_quick_or_narrower_scope"
    assert result.suggested_retry_payload.run_scope == "quick"
    assert result.suggested_ui_focus == "abort"
    assert any(f.title == "Run aborted or timed out" for f in result.top_findings)


def test_copilot_can_build_narrowed_fields_retry_for_long_text_failure() -> None:
    copilot = OperatorCopilot()

    request_data = _build_request(
        desired_fields=["title", "url", "description", "content"],
        run_scope="standard",
    )
    pipeline_result = _build_pipeline_result(
        output_records=4,
        avg_completeness=0.41,
        rejected_low_completeness_records=6,
        rejected_bad_description_records=3,
        weak_description_records=4,
        chosen_strategy="html_trial",
        chosen_runtime_mode="http",
        final_runtime_mode="http",
    )

    result = copilot.analyze_post_run(request_data, pipeline_result)

    assert result.recommended_action == "narrow_long_text_fields_or_review_detail_extraction"
    assert result.suggested_retry_payload.desired_fields == ["title", "url"]
    assert result.suggested_retry_payload.run_scope == "standard"
    assert any(
        f.title == "Quality gate rejected or weakened part of the dataset"
        for f in result.top_findings
    )


def test_copilot_uses_recovery_artifacts_when_zero_output_has_debug_path() -> None:
    copilot = OperatorCopilot()

    request_data = _build_request()
    pipeline_result = _build_pipeline_result(
        runner_status="error",
        cleaner_status="error",
        output_records=0,
        recovery_artifacts=[
            {
                "failure_kind": "empty_extraction",
                "domain": "example.com",
                "runtime_mode": "http",
                "traversal_mode": "listing_only",
                "signals": ["records:0"],
                "notes": ["runtime=http"],
            }
        ],
    )

    result = copilot.analyze_post_run(request_data, pipeline_result)

    assert result.recommended_action == "inspect_recovery_artifacts_then_retry"
    assert result.suggested_ui_focus == "recovery_artifacts"
    assert any(f.title == "Recovery artifacts are available" for f in result.top_findings)


def test_pipeline_copilot_route_returns_structured_response() -> None:
    main_module = importlib.import_module("app.main")

    with TestClient(main_module.app) as client:
        response = client.post(
            "/pipeline/copilot",
            json={
                "request": _build_request(),
                "pipeline_result": _build_pipeline_result(
                    output_records=0,
                    runner_status="error",
                    cleaner_status="error",
                    errors=["No usable records after cleaning"],
                ),
                "mode": "post_run_analysis",
            },
        )

    assert response.status_code == 200, response.text
    payload = response.json()

    assert payload["status"] == "ok"
    assert "summary" in payload
    assert "top_findings" in payload
    assert "recommended_action" in payload
    assert "suggested_retry_payload" in payload
    assert payload["suggested_retry_payload"]["run_scope"] == "quick"

def test_copilot_humanizes_summary_and_operator_notes() -> None:
    copilot = OperatorCopilot()

    request_data = _build_request()
    pipeline_result = _build_pipeline_result(
        output_records=8,
        avg_completeness=0.91,
        chosen_strategy="html_trial",
        chosen_runtime_mode="http",
        final_runtime_mode="http",
    )

    result = copilot.analyze_post_run(request_data, pipeline_result)

    joined_notes = " ".join(result.operator_notes).lower()

    assert "chosen_strategy=" not in joined_notes
    assert "chosen_runtime=" not in joined_notes
    assert "final execution path" in joined_notes
    assert "final runtime" in joined_notes

    assert "task_type=" not in result.summary
    assert "runtime=" not in result.summary
    assert "ecommerce scraping" in result.summary.lower()    

def test_copilot_humanizes_adaptive_finding_explanation() -> None:
    copilot = OperatorCopilot()

    request_data = _build_request()
    pipeline_result = _build_pipeline_result(
        output_records=6,
        avg_completeness=0.77,
        chosen_strategy="adaptive_switch_api_trial",
        chosen_runtime_mode="api",
        final_runtime_mode="api",
    )

    result = copilot.analyze_post_run(request_data, pipeline_result)

    adaptive = next(
        (f for f in result.top_findings if "adaptive" in f.title.lower()),
        None,
    )

    assert adaptive is not None
    assert "chosen_strategy=" not in adaptive.explanation
    assert "chosen_runtime=" not in adaptive.explanation
    assert "final strategy" in adaptive.explanation.lower()
    assert "final runtime" in adaptive.explanation.lower()
    assert "adaptive_switch_api_trial" in adaptive.evidence
    assert "api" in adaptive.evidence

def test_copilot_detects_repeated_timeout_pattern_from_history() -> None:
    copilot = OperatorCopilot()

    request_data = _build_request()
    pipeline_result = _build_pipeline_result(
        status="error",
        runner_status="error",
        cleaner_status="error",
        output_records=0,
        abort_reason="Stage 'run' timed out after 60s.",
        timed_out_stage="run",
        errors=["Stage 'run' timed out after 60s."],
    )

    history_context = [
        _build_pipeline_result(
            status="error",
            runner_status="error",
            cleaner_status="error",
            output_records=0,
            abort_reason="Stage 'run' timed out after 60s.",
            timed_out_stage="run",
        ),
        _build_pipeline_result(
            status="error",
            runner_status="error",
            cleaner_status="error",
            output_records=0,
            abort_reason="Stage 'run' timed out after 45s.",
            timed_out_stage="run",
        ),
    ]

    result = copilot.analyze_post_run(
        request_data,
        pipeline_result,
        history_context=history_context,
    )

    repeated = next(
        (f for f in result.top_findings if "same pattern" in f.title.lower()),
        None,
    )

    assert repeated is not None
    assert "timeout" in repeated.explanation.lower()
    assert "matching_recent_runs=2" in repeated.evidence
    assert any("repeated pattern" in note.lower() for note in result.operator_notes)


def test_pipeline_copilot_route_passes_history_context() -> None:
    main_module = importlib.import_module("app.main")

    with TestClient(main_module.app) as client:
        response = client.post(
            "/pipeline/copilot",
            json={
                "request": _build_request(),
                "pipeline_result": _build_pipeline_result(
                    status="error",
                    runner_status="error",
                    cleaner_status="error",
                    output_records=0,
                    abort_reason="Stage 'run' timed out after 60s.",
                    timed_out_stage="run",
                    errors=["Stage 'run' timed out after 60s."],
                ),
                "history_context": [
                    _build_pipeline_result(
                        status="error",
                        runner_status="error",
                        cleaner_status="error",
                        output_records=0,
                        abort_reason="Stage 'run' timed out after 60s.",
                        timed_out_stage="run",
                    ),
                    _build_pipeline_result(
                        status="error",
                        runner_status="error",
                        cleaner_status="error",
                        output_records=0,
                        abort_reason="Stage 'run' timed out after 45s.",
                        timed_out_stage="run",
                    ),
                ],
                "mode": "post_run_analysis",
            },
        )

    assert response.status_code == 200, response.text
    payload = response.json()

    history_finding = next(
        (f for f in payload["top_findings"] if "same pattern" in f["title"].lower()),
        None,
    )

    assert history_finding is not None
    assert "matching_recent_runs=2" in history_finding["evidence"]

def test_copilot_timeout_retry_payload_uses_scope_down_profile() -> None:
    copilot = OperatorCopilot()

    request_data = _build_request(
        desired_fields=["title", "url", "description", "content"],
        run_scope="standard",
    )
    pipeline_result = _build_pipeline_result(
        status="error",
        runner_status="error",
        cleaner_status="error",
        output_records=0,
        abort_reason="Stage 'run' timed out after 60s.",
        timed_out_stage="run",
        errors=["Stage 'run' timed out after 60s."],
    )

    result = copilot.analyze_post_run(request_data, pipeline_result)

    assert result.suggested_retry_payload.retry_profile == "scope_down_for_timeout"
    assert result.suggested_retry_payload.run_scope == "quick"
    assert result.suggested_retry_payload.desired_fields == ["title", "url"]
    assert result.suggested_retry_payload.retry_hint


def test_copilot_recovery_retry_payload_uses_safer_retry_profile() -> None:
    copilot = OperatorCopilot()

    request_data = _build_request(
        desired_fields=["title", "url", "description"],
        run_scope="standard",
    )
    pipeline_result = _build_pipeline_result(
        runner_status="error",
        cleaner_status="error",
        output_records=0,
        recovery_artifacts=[
            {
                "failure_kind": "empty_extraction",
                "domain": "example.com",
                "runtime_mode": "http",
                "traversal_mode": "listing_only",
                "signals": ["records:0"],
                "notes": ["runtime=http"],
            }
        ],
    )

    result = copilot.analyze_post_run(request_data, pipeline_result)

    assert result.suggested_retry_payload.retry_profile == "safer_retry"
    assert result.suggested_retry_payload.run_scope == "quick"
    assert result.suggested_retry_payload.desired_fields == ["title", "url"]


def test_copilot_api_retry_payload_uses_keep_api_bias_profile() -> None:
    copilot = OperatorCopilot()

    request_data = _build_request(
        task_text="Scrape quote text and author from API-backed page",
        targets=["https://quotes.toscrape.com/js/"],
        desired_fields=["title", "description"],
        run_scope="quick",
    )
    pipeline_result = _build_pipeline_result(
        task_type="generic_web_scraping",
        output_records=12,
        avg_completeness=0.88,
        has_api_plan=True,
        diagnostics_notes=[
            "API discovery best candidate: endpoint=https://quotes.toscrape.com/api/quotes?page=1, records_path=quotes, pagination_mode=page_param.",
            "API discovery promoted runtime_mode=api with endpoint=https://quotes.toscrape.com/api/quotes?page=1, records_path=quotes, pagination_mode=page_param.",
        ],
        chosen_strategy="api_trial",
        chosen_runtime_mode="api",
        final_runtime_mode="api",
    )

    result = copilot.analyze_post_run(request_data, pipeline_result)

    assert result.suggested_retry_payload.retry_profile == "keep_api_bias"
    assert result.suggested_retry_payload.run_scope == "quick"
    assert result.suggested_retry_payload.targets == ["https://quotes.toscrape.com/js/"]


def test_copilot_budget_retry_payload_uses_split_strategy_profile() -> None:
    copilot = OperatorCopilot()

    request_data = _build_request()
    pipeline_result = _build_pipeline_result(
        output_records=500,
        avg_completeness=0.92,
        diagnostics_notes=[
            "Budget hits: max_listing_pages=ok, max_detail_pages=ok, max_output_records=hit(500). final_runtime=api, records_extracted=500, pages_fetched=25."
        ],
        chosen_strategy="api_trial",
        chosen_runtime_mode="api",
        final_runtime_mode="api",
    )

    result = copilot.analyze_post_run(request_data, pipeline_result)

    assert result.suggested_retry_payload.retry_profile == "split_strategy_hint_for_budget_cap"
    assert result.suggested_retry_payload.run_scope == "standard"
    assert result.suggested_retry_payload.retry_hint 

def test_copilot_does_not_treat_challenge_js_as_valid_api_path() -> None:
    copilot = OperatorCopilot()

    request_data = _build_request(
        targets=["https://www.booking.com/"],
        desired_fields=["title", "price", "url"],
        run_scope="quick",
    )
    pipeline_result = _build_pipeline_result(
        task_type="ecommerce_scraping",
        runner_status="ok",
        cleaner_status="partial",
        output_records=0,
        has_api_plan=True,
        diagnostics_notes=[
            "API candidate #1: url=https://www.booking.com/__challenge_xxx/challenge.js, source=js_bundle, score=-1.5, selection_score=1.5, verdict=accepted, reject_reason=selected_best_candidate, status=None, content_type=None, json=False, records_api=False, sample_keys=[], pagination_hints=[], notes=['js_bundle_probe_found=0', 'js_scanned_no_api']",
            "API discovery best candidate: url=https://www.booking.com/__challenge_xxx/challenge.js, source=js_bundle, score=-1.5, status=None, content_type=None, json=False, records_api=False, sample_keys=[], pagination_hints=[], notes=['js_bundle_probe_found=0', 'js_scanned_no_api'].",
        ],
    )

    result = copilot.analyze_post_run(request_data, pipeline_result)

    assert result.recommended_action != "prefer_api_path_for_retry"
    assert not any(
        f.title == "API path is available and likely preferred"
        for f in result.top_findings
    )

def test_copilot_does_not_treat_all_ok_budget_note_as_budget_cap() -> None:
    copilot = OperatorCopilot()

    request_data = _build_request()
    pipeline_result = _build_pipeline_result(
        output_records=20,
        avg_completeness=0.84,
        diagnostics_notes=[
            "Budget hits: max_listing_pages=ok, max_detail_pages=ok, max_output_records=ok. final_runtime=http, records_extracted=20, pages_fetched=21."
        ],
        chosen_strategy="html_trial",
        chosen_runtime_mode="http",
        final_runtime_mode="http",
    )

    result = copilot.analyze_post_run(request_data, pipeline_result)

    assert result.recommended_action != "result_is_valid_but_capped_consider_full_or_split_strategy"
    assert not any(
        f.title == "Run was capped by runtime budgets"
        for f in result.top_findings
    )
    assert result.suggested_retry_payload.retry_profile != "split_strategy_hint_for_budget_cap"     

def test_copilot_distinguishes_no_signal_zero_output_from_generic_retry() -> None:
    copilot = OperatorCopilot()

    request_data = _build_request(
        targets=["https://www.booking.com/"],
        desired_fields=["title", "price", "url", "description"],
        run_scope="standard",
    )
    pipeline_result = _build_pipeline_result(
        task_type="ecommerce_scraping",
        runner_status="ok",
        cleaner_status="partial",
        output_records=0,
        warnings=[
            "Traversal mode remained manual_review; downstream runner may need fallback heuristics.",
            "No listing records extracted from https://www.booking.com/",
            "Cleaner produced zero output records.",
        ],
        recovery_artifacts=[
            {
                "failure_kind": "empty_extraction",
                "domain": "www.booking.com",
                "runtime_mode": "http",
                "traversal_mode": "manual_review",
                "signals": ["records:0"],
                "notes": [
                    "No strong extraction signals detected at probe stage.",
                    "Scope still has unresolved details that should be clarified before fixed-price commitment.",
                ],
            }
        ],
        chosen_strategy="html_trial",
        chosen_runtime_mode="http",
        final_runtime_mode="http",
    )
    pipeline_result["build_summary"] = (
        "Built scraper config for 1 domain(s); runtime=http, traversal=manual_review, "
        "pagination=none, fields=4, api_candidates=0, embedded_candidates=0, warnings=2."
    )
    pipeline_result["exploration_summary"] = (
        "www.booking.com: type=product_catalog, mode=manual_review_needed, pagination=none, blockers=none"
    )

    result = copilot.analyze_post_run(request_data, pipeline_result)

    assert result.recommended_action == "review_site_fit_or_runtime_constraints_before_retry"
    assert result.suggested_ui_focus == "diagnostics"
    assert result.suggested_retry_payload.retry_profile == "safer_retry"
    assert result.suggested_retry_payload.run_scope == "quick"
    assert any(f.title == "No strong extraction signal is visible" for f in result.top_findings)


def test_copilot_surfaces_browser_runtime_block_when_present() -> None:
    copilot = OperatorCopilot()

    request_data = _build_request(run_scope="standard")
    pipeline_result = _build_pipeline_result(
        runner_status="ok",
        cleaner_status="partial",
        output_records=0,
        diagnostics_notes=[
            "Adaptive switch skipped: attempted http -> browser was blocked on Windows because browser runtime is unstable in this environment.",
            "Budget hits: max_listing_pages=ok, max_detail_pages=ok, max_output_records=ok. final_runtime=http, records_extracted=0, pages_fetched=1.",
        ],
        warnings=[
            "No listing records extracted from https://example.com/",
            "Cleaner produced zero output records.",
        ],
    )
    pipeline_result["build_summary"] = (
        "Built scraper config for 1 domain(s); runtime=http, traversal=manual_review, pagination=none."
    )
    pipeline_result["exploration_summary"] = (
        "example.com: type=product_catalog, mode=manual_review_needed, pagination=none, blockers=none"
    )

    result = copilot.analyze_post_run(request_data, pipeline_result)

    assert any(f.title == "Browser fallback is unavailable in the current environment" for f in result.top_findings)
    assert any("browser fallback" in note.lower() for note in result.operator_notes)                  