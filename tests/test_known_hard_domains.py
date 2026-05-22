from __future__ import annotations

import pytest
from app.known_hard_domains import lookup_hard_domain, build_hard_domain_note, HARD_DOMAINS
from app.explorer.exploration_planner import _enrich_from_known_hard_domains


# --- lookup_hard_domain ---

@pytest.mark.parametrize("url", [
    "https://www.amazon.com/dp/B09XYZ",
    "https://amazon.com/dp/B09XYZ",
    "https://www.amazon.co.uk/s?k=shoes",
    "https://amazon.fr/gp/product/123",
    "https://amazon.de/s?q=laptop",
])
def test_amazon_variants_match(url: str) -> None:
    assert lookup_hard_domain(url) is not None


@pytest.mark.parametrize("url", [
    "https://www.linkedin.com/jobs/",
    "https://linkedin.com/in/someone",
])
def test_linkedin_matches(url: str) -> None:
    profile = lookup_hard_domain(url)
    assert profile is not None
    assert "login_required" in profile.blocker_types


def test_google_search_matches() -> None:
    profile = lookup_hard_domain("https://www.google.com/search?q=test")
    assert profile is not None
    assert profile.path_prefix == "/search"


def test_google_home_does_not_match() -> None:
    assert lookup_hard_domain("https://www.google.com/") is None


def test_instagram_matches() -> None:
    profile = lookup_hard_domain("https://www.instagram.com/explore/")
    assert profile is not None
    assert "js_rendering_required" in profile.blocker_types


def test_x_com_matches() -> None:
    profile = lookup_hard_domain("https://x.com/home")
    assert profile is not None


def test_twitter_com_matches() -> None:
    profile = lookup_hard_domain("https://twitter.com/home")
    assert profile is not None


def test_unknown_domain_returns_none() -> None:
    assert lookup_hard_domain("https://example.com/items") is None


def test_empty_url_returns_none() -> None:
    assert lookup_hard_domain("") is None


def test_invalid_url_returns_none() -> None:
    assert lookup_hard_domain("not-a-url-at-all") is None


# --- build_hard_domain_note ---

def test_note_contains_domain_and_reason() -> None:
    profile = lookup_hard_domain("https://www.amazon.com/dp/B09")
    assert profile is not None
    note = build_hard_domain_note(profile, "amazon.com")
    assert "amazon.com" in note
    assert "KNOWN HARD DOMAIN" in note
    assert "HTTP" in note


def test_note_mentions_official_api_when_available() -> None:
    profile = lookup_hard_domain("https://www.amazon.com/dp/B09")
    assert profile is not None
    note = build_hard_domain_note(profile, "amazon.com")
    assert "Amazon Product Advertising API" in note


def test_note_no_official_api_mention_for_airbnb() -> None:
    profile = lookup_hard_domain("https://www.airbnb.com/rooms/123")
    assert profile is not None
    note = build_hard_domain_note(profile, "airbnb.com")
    assert "Official API" not in note


# --- _enrich_from_known_hard_domains ---

def test_enrich_adds_blockers_for_amazon() -> None:
    blockers, mode, notes = _enrich_from_known_hard_domains(
        "https://www.amazon.com/dp/B09",
        [],
        "html_listing_then_detail",
        [],
    )
    assert "known_antibot_domain" in blockers
    assert "anti_bot_detected" in blockers


def test_enrich_overrides_extraction_mode_for_amazon() -> None:
    _, mode, _ = _enrich_from_known_hard_domains(
        "https://www.amazon.com/dp/B09",
        [],
        "html_listing_then_detail",
        [],
    )
    assert mode == "browser_first"


def test_enrich_overrides_extraction_mode_for_linkedin() -> None:
    _, mode, _ = _enrich_from_known_hard_domains(
        "https://www.linkedin.com/jobs/",
        [],
        "html_listing_then_detail",
        [],
    )
    assert mode == "manual_review_needed"


def test_enrich_note_prepended_first() -> None:
    _, _, notes = _enrich_from_known_hard_domains(
        "https://www.amazon.com/dp/B09",
        [],
        "html_listing_then_detail",
        ["existing note"],
    )
    assert "KNOWN HARD DOMAIN" in notes[0]
    assert "existing note" in notes


def test_enrich_does_not_duplicate_blockers() -> None:
    blockers, _, _ = _enrich_from_known_hard_domains(
        "https://www.amazon.com/dp/B09",
        ["anti_bot_detected"],
        "html_listing_then_detail",
        [],
    )
    assert blockers.count("anti_bot_detected") == 1


def test_enrich_unknown_domain_unchanged() -> None:
    original_blockers = ["probe_error"]
    original_mode = "html_listing_then_detail"
    original_notes = ["some note"]
    blockers, mode, notes = _enrich_from_known_hard_domains(
        "https://example.com/items",
        original_blockers,
        original_mode,
        original_notes,
    )
    assert blockers == original_blockers
    assert mode == original_mode
    assert notes == original_notes


def test_enrich_does_not_duplicate_note() -> None:
    from app.known_hard_domains import build_hard_domain_note, lookup_hard_domain
    profile = lookup_hard_domain("https://www.amazon.com/dp/B09")
    assert profile is not None
    existing_note = build_hard_domain_note(profile, "www.amazon.com")
    _, _, notes = _enrich_from_known_hard_domains(
        "https://www.amazon.com/dp/B09",
        [],
        "html_listing_then_detail",
        [existing_note],
    )
    assert notes.count(existing_note) == 1


# --- integration: build_target_exploration ---

def test_build_target_exploration_amazon_gets_hard_domain_blockers() -> None:
    from app.explorer.exploration_planner import build_target_exploration
    from app.schemas import TargetProbeResult, EvaluationReport, TaskAnalysis, ComplexityReport, EffortEstimate, PriceEstimate, RecommendedStack, ExecutionBrief

    probe = TargetProbeResult(
        url="https://www.amazon.com/dp/B09",
        status_code=200,
        is_html=True,
    )

    report = EvaluationReport(
        task_summary="test",
        task_analysis=TaskAnalysis(
            task_type="ecommerce_scraping",
            scope_signals=[],
            questions_for_client=[],
            bid_recommendation="good_fit",
            task_risks_from_brief=[],
        ),
        targets=[probe],
        complexity=ComplexityReport(score=30, level="medium", reasoning=[]),
        recommended_stack=RecommendedStack(primary=[], fallback=[], anti_bot=[]),
        mechanics=[],
        effort_estimate=EffortEstimate(hours_min=4, hours_max=8, confidence="medium"),
        price_estimate=PriceEstimate(
            fixed_price_min=200, fixed_price_max=400,
            hourly_equivalent_min=25, hourly_equivalent_max=50, basis="standard"
        ),
        risks=[],
        execution_brief_for_agent_2=ExecutionBrief(
            preferred_strategy="http_parse_first",
            output_format="csv",
            validation_rules=[],
            detail_pages_required=False,
        ),
        human_summary="",
        markdown_report="",
    )

    result = build_target_exploration(report, probe)
    assert "known_antibot_domain" in result.blockers
    assert result.recommended_extraction_mode == "browser_first"
    assert any("KNOWN HARD DOMAIN" in n for n in result.extraction_path_notes)
