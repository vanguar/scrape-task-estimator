from __future__ import annotations

from urllib.parse import urlparse

from app.schemas import EvaluationReport, TargetProbeResult
from app.schemas_explorer import (
    BlockerType,
    ExtractionMode,
    SiteSignalSummary,
    SiteTargetExploration,
)
from app.explorer.api_candidate_detector import (
    build_api_candidates,
    build_embedded_data_candidates,
)
from app.explorer.pagination_detector import detect_pagination_type
from app.explorer.site_classifier import classify_site_type
from app.known_hard_domains import build_hard_domain_note, lookup_hard_domain


def _domain_from_url(url: str) -> str:
    try:
        return urlparse(url).netloc
    except Exception:
        return ""


def _guess_listing_pages(probe: TargetProbeResult) -> list[str]:
    url = probe.final_url or probe.url
    if probe.has_listing_hint:
        return [url]
    return []


def _guess_detail_pages(probe: TargetProbeResult) -> list[str]:
    url = probe.final_url or probe.url
    examples: list[str] = []

    if probe.has_detail_page_hint:
        examples.append(f"{url} -> item/detail links detected")

    return examples


def _build_blockers(probe: TargetProbeResult) -> list[BlockerType]:
    blockers: list[BlockerType] = []

    if probe.error:
        blockers.append("probe_error")

    if probe.has_login_hint:
        blockers.append("login_required")

    if probe.anti_bot_hint:
        blockers.append("anti_bot_detected")

    if probe.is_probably_js_heavy:
        blockers.append("js_rendering_required")

    if probe.status_code in (401, 403, 429):
        blockers.append("access_limited")

    if not probe.has_listing_hint and not probe.has_table_hint and not probe.has_api_hint and not probe.is_html:
        blockers.append("unknown_structure")

    deduped: list[BlockerType] = []
    seen = set()
    for item in blockers:
        if item not in seen:
            seen.add(item)
            deduped.append(item)

    return deduped


def _looks_like_direct_api_target(probe: TargetProbeResult) -> bool:
    final_url = str(probe.final_url or probe.url or "").strip().lower()
    content_type = str(probe.content_type or "").strip().lower()

    if not final_url:
        return False

    # Strong direct API signals only.
    # Important: plain HTML listing paths like /products or /search
    # must NOT be treated as direct API targets.
    if "application/json" in content_type:
        return True

    if final_url.endswith(".json") or ".json?" in final_url:
        return True

    strong_url_markers = (
        "/api/",
        "/graphql/",
        "/wp-json/",
        "?format=json",
        "&format=json",
        "?output=json",
        "&output=json",
        "?view=json",
        "&view=json",
    )
    if any(marker in final_url for marker in strong_url_markers):
        return True

    return False


def _select_extraction_mode(
    evaluation: EvaluationReport,
    probe: TargetProbeResult,
) -> ExtractionMode:
    preferred = evaluation.execution_brief_for_agent_2.preferred_strategy
    task_type = evaluation.task_analysis.task_type

    if task_type == "document_extraction":
        return "document_parse_first"

    if probe.error:
        return "manual_review_needed"

    # Direct API target only for genuinely strong API-like URLs / content types.
    if _looks_like_direct_api_target(probe):
        return "api_first"

    # HTML page + API hint + JS-heavy shell => usually embedded JSON / app-state first.
    if probe.has_api_hint and probe.is_html and (probe.is_probably_js_heavy or probe.script_count >= 5):
        return "json_embedded_first"

    # JS-heavy page without a clean direct API target => browser first.
    if probe.is_probably_js_heavy:
        return "browser_first"

    # Stable HTML structures should beat weak API hints.
    if probe.has_table_hint and not evaluation.execution_brief_for_agent_2.detail_pages_required:
        return "html_table_extract"

    if probe.has_listing_hint:
        return "html_listing_then_detail"

    # Non-HTML target with API hint is still a good API-first case.
    if probe.has_api_hint and not probe.is_html:
        return "api_first"

    # Weak fallback: allow api_first only when there is API hint
    # and there is no stronger HTML listing/table interpretation.
    if probe.has_api_hint and not probe.has_listing_hint and not probe.has_table_hint:
        return "api_first"

    if preferred == "playwright_first_then_probe_api":
        return "browser_first"

    if preferred == "probe_api_first_then_fallback_to_html":
        return "api_first"

    return "manual_review_needed"


def _build_notes(evaluation: EvaluationReport, probe: TargetProbeResult) -> list[str]:
    notes: list[str] = []

    if probe.has_listing_hint:
        notes.append("Target looks like a listing/catalog entry point.")

    if probe.has_detail_page_hint and evaluation.execution_brief_for_agent_2.detail_pages_required:
        notes.append("Requested fields likely require detail-page traversal.")

    if probe.has_pagination_hint:
        notes.append("Pagination handling will likely be required.")

    if probe.has_api_hint:
        notes.append("API/XHR or embedded JSON should be checked before selector-based scraping.")

    if probe.has_table_hint:
        notes.append("Page may support direct table extraction.")

    if probe.is_probably_js_heavy:
        notes.append("JS-heavy rendering detected; browser fallback may be needed.")

    if probe.anti_bot_hint:
        notes.append("Anti-bot signals detected; execution must stay polite and conservative.")

    if probe.has_login_hint:
        notes.append("Authenticated flow may block normal crawling.")

    if not notes:
        notes.append("No strong extraction signals detected at probe stage.")

    return notes


def _enrich_from_known_hard_domains(
    url: str,
    blockers: list[BlockerType],
    extraction_mode: ExtractionMode,
    notes: list[str],
) -> tuple[list[BlockerType], ExtractionMode, list[str]]:
    from urllib.parse import urlparse

    try:
        parsed = urlparse(url)
        domain = parsed.netloc
        path = parsed.path or "/"
    except Exception:
        return blockers, extraction_mode, notes

    profile = lookup_hard_domain(url)
    if profile is None:
        return blockers, extraction_mode, notes

    new_blockers = list(blockers)
    for bt in profile.blocker_types:
        if bt not in new_blockers:
            new_blockers.append(bt)  # type: ignore[arg-type]

    new_mode: ExtractionMode = profile.extraction_mode  # type: ignore[assignment]

    new_notes = list(notes)
    hard_note = build_hard_domain_note(profile, domain)
    if hard_note not in new_notes:
        new_notes.insert(0, hard_note)

    return new_blockers, new_mode, new_notes


def build_target_exploration(
    evaluation: EvaluationReport,
    probe: TargetProbeResult,
) -> SiteTargetExploration:
    site_type, confidence = classify_site_type(
        task_type=evaluation.task_analysis.task_type,
        probe=probe,
    )

    target_url = probe.final_url or probe.url
    blockers = _build_blockers(probe)
    extraction_mode = _select_extraction_mode(evaluation, probe)
    notes = _build_notes(evaluation, probe)
    blockers, extraction_mode, notes = _enrich_from_known_hard_domains(
        target_url, blockers, extraction_mode, notes
    )

    return SiteTargetExploration(
        url=probe.url,
        final_url=probe.final_url,
        domain=_domain_from_url(target_url),
        status_code=probe.status_code,
        title=probe.title,
        site_type=site_type,
        confidence=confidence,
        listing_pages_detected=_guess_listing_pages(probe),
        detail_pages_detected=_guess_detail_pages(probe),
        pagination_type=detect_pagination_type(probe),
        possible_api_endpoints=build_api_candidates(probe),
        possible_embedded_data_sources=build_embedded_data_candidates(probe),
        blockers=blockers,
        recommended_extraction_mode=extraction_mode,
        extraction_path_notes=notes,
        signal_summary=SiteSignalSummary(
            is_html=probe.is_html,
            is_probably_js_heavy=probe.is_probably_js_heavy,
            has_pagination_hint=probe.has_pagination_hint,
            has_login_hint=probe.has_login_hint,
            has_api_hint=probe.has_api_hint,
            has_table_hint=probe.has_table_hint,
            has_listing_hint=probe.has_listing_hint,
            has_detail_page_hint=probe.has_detail_page_hint,
            anti_bot_hint=probe.anti_bot_hint,
            item_link_count=probe.item_link_count,
            internal_link_count=probe.internal_link_count,
            form_count=probe.form_count,
            script_count=probe.script_count,
            detected_signals=probe.detected_signals,
        ),
    )