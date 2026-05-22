"""
Site-tier matrix smoke tests.

Tier categories
───────────────
EASY   — purpose-built scraping sandboxes, plain HTML/JSON, no anti-bot.
         Expectation: full pipeline succeeds with real records.

MEDIUM — real public sites, mostly static HTML, light JS, no aggressive bot protection.
         Expectation: pipeline succeeds or produces partial results; key fields present.

HARD   — sites with aggressive anti-bot, JS fingerprinting, or login walls.
         Expectation: pipeline identifies the domain correctly, warns gracefully,
         does NOT crash.  We only probe / classify — no browser run without a proxy.

All tests marked @pytest.mark.external hit real network.
Slow tests are additionally marked @pytest.mark.slow_external.
"""
from __future__ import annotations

import pytest

from app.orchestrator import Orchestrator
from app.probes.http_probe import probe_url
from app.known_hard_domains import lookup_hard_domain
from app.schemas import EvaluateRequest, EvaluationReport, TargetProbeResult
from app.schemas import TaskAnalysis, ComplexityReport, EffortEstimate, PriceEstimate
from app.schemas import RecommendedStack, ExecutionBrief
from app.explorer.exploration_planner import build_target_exploration

# Marks applied per-test below; no module-wide pytestmark so that
# classification-only (sync, no-network) tests can run without -m external.


# ═══════════════════════════════════════════════════════════════
#  HELPERS
# ═══════════════════════════════════════════════════════════════

def _stub_evaluation(url: str) -> EvaluationReport:
    """Minimal EvaluationReport sufficient to drive build_target_exploration."""
    probe = TargetProbeResult(url=url, status_code=200, is_html=True)
    return EvaluationReport(
        task_summary="matrix test",
        task_analysis=TaskAnalysis(
            task_type="generic_web_scraping",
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
            fixed_price_min=100, fixed_price_max=300,
            hourly_equivalent_min=25, hourly_equivalent_max=50, basis="standard",
        ),
        risks=[],
        execution_brief_for_agent_2=ExecutionBrief(
            preferred_strategy="http_parse_first",
            output_format="json",
            validation_rules=[],
            detail_pages_required=False,
        ),
        human_summary="",
        markdown_report="",
    )


# ═══════════════════════════════════════════════════════════════
#  TIER 1 — EASY
#  Purpose-built scraping sandboxes.  Full pipeline, expect data.
# ═══════════════════════════════════════════════════════════════

@pytest.mark.slow_external
@pytest.mark.timeout(180)
async def test_easy_scrapethissite_countries_html_table() -> None:
    """
    scrapethissite.com/pages/simple/ — classic HTML <table> with countries.
    Expected: table extraction, ≥10 records, country + capital present.
    """
    orchestrator = Orchestrator()
    request = EvaluateRequest(
        task_text="Scrape country name, capital and population from the countries table",
        targets=["https://www.scrapethissite.com/pages/simple/"],
        desired_fields=["name", "capital", "population"],
        output_format="json",
    )
    _, _, build_result, _, runner_result, cleaning_result, _ = (
        await orchestrator.run_full_pipeline(request)
    )

    assert runner_result.status in {"ok", "partial"}, (
        f"runner status={runner_result.status!r}  errors={runner_result.errors[:3]}"
    )
    assert cleaning_result.quality_report.output_records >= 10, (
        f"Expected ≥10 records, got {cleaning_result.quality_report.output_records}"
    )
    records = cleaning_result.export_bundle.records
    first = records[0]
    assert first.get("name") or first.get("capital"), (
        f"Expected name/capital in first record, got keys: {list(first.keys())}"
    )


@pytest.mark.slow_external
@pytest.mark.timeout(180)
async def test_easy_quotes_toscrape_html_version() -> None:
    """
    quotes.toscrape.com (plain HTML, no JS) — quotes with author tags.
    Expected: ≥5 records, quote text present.
    """
    orchestrator = Orchestrator()
    request = EvaluateRequest(
        task_text="Scrape quote text and author name from the quotes listing",
        targets=["https://quotes.toscrape.com/"],
        desired_fields=["title", "description"],
        output_format="json",
    )
    _, _, build_result, _, runner_result, cleaning_result, _ = (
        await orchestrator.run_full_pipeline(request)
    )

    assert runner_result.status in {"ok", "partial"}, (
        f"runner status={runner_result.status!r}  errors={runner_result.errors[:3]}"
    )
    assert cleaning_result.quality_report.output_records >= 5, (
        f"Expected ≥5 records, got {cleaning_result.quality_report.output_records}"
    )
    records = cleaning_result.export_bundle.records
    texts = [r for r in records if r.get("title") or r.get("description")]
    assert texts, f"Expected records with title/description, got: {records[:2]}"


@pytest.mark.slow_external
@pytest.mark.timeout(180)
async def test_easy_dummyjson_products_json_api() -> None:
    """
    dummyjson.com/products — open JSON API.
    Expected: api runtime, ≥10 records, title + price present.
    """
    orchestrator = Orchestrator()
    request = EvaluateRequest(
        task_text="Scrape product title, price and description",
        targets=["https://dummyjson.com/products"],
        desired_fields=["title", "price", "description"],
        output_format="json",
    )
    _, _, build_result, strategy_decision, runner_result, cleaning_result, _ = (
        await orchestrator.run_full_pipeline(request)
    )

    assert runner_result.status in {"ok", "partial"}
    assert cleaning_result.quality_report.output_records >= 10
    assert build_result.config.api_extraction_plan is not None, (
        "Expected API plan for dummyjson"
    )
    records = cleaning_result.export_bundle.records
    assert records[0].get("title"), "title missing in first record"


# ═══════════════════════════════════════════════════════════════
#  TIER 2 — MEDIUM
#  Real public sites, mostly HTML, manageable structure.
# ═══════════════════════════════════════════════════════════════

@pytest.mark.slow_external
@pytest.mark.timeout(240)
async def test_medium_hackernews_top_stories() -> None:
    """
    news.ycombinator.com — clean HTML listing, no anti-bot.
    Expected: ≥5 records, title/url present.  No guaranteed runtime mode.
    """
    orchestrator = Orchestrator()
    request = EvaluateRequest(
        task_text="Scrape story title, url and score from the Hacker News front page",
        targets=["https://news.ycombinator.com/"],
        desired_fields=["title", "url", "score"],
        output_format="json",
    )
    _, _, build_result, strategy_decision, runner_result, cleaning_result, _ = (
        await orchestrator.run_full_pipeline(request)
    )

    assert runner_result.status in {"ok", "partial"}, (
        f"HN runner status={runner_result.status!r}  errors={runner_result.errors[:3]}"
    )
    assert cleaning_result.quality_report.output_records >= 5, (
        f"Expected ≥5 HN records, got {cleaning_result.quality_report.output_records}"
    )
    records = cleaning_result.export_bundle.records
    titles = [r for r in records if r.get("title")]
    assert titles, f"Expected records with title, got: {records[:2]}"


@pytest.mark.slow_external
@pytest.mark.timeout(240)
async def test_medium_wikipedia_web_scraping_article() -> None:
    """
    en.wikipedia.org/wiki/Web_scraping — pure HTML, dense content.
    Expected: records extracted, text/description fields populated.
    Runtime may be http or browser (JS redirect handling varies).
    """
    orchestrator = Orchestrator()
    request = EvaluateRequest(
        task_text="Scrape section headings and paragraph text from the Wikipedia article",
        targets=["https://en.wikipedia.org/wiki/Web_scraping"],
        desired_fields=["title", "description"],
        output_format="json",
    )
    _, _, build_result, _, runner_result, cleaning_result, _ = (
        await orchestrator.run_full_pipeline(request)
    )

    # Wikipedia is well-behaved; pipeline must not hard-crash
    assert runner_result.status in {"ok", "partial", "error"}, (
        f"Unexpected status: {runner_result.status!r}"
    )
    # Either we got records OR we got a meaningful diagnostic
    got_records = cleaning_result.quality_report.output_records > 0
    got_notes = bool(build_result.config.notes)
    assert got_records or got_notes, (
        "Expected either records or pipeline notes for Wikipedia"
    )


@pytest.mark.slow_external
@pytest.mark.timeout(240)
async def test_medium_github_trending_repos() -> None:
    """
    github.com/trending — JS-heavy SPA, but content is server-rendered too.
    Expected: pipeline runs without crashing; may or may not extract records
    (browser or hybrid mode expected due to JS signals).
    """
    orchestrator = Orchestrator()
    request = EvaluateRequest(
        task_text="Scrape repository name, description and stars from GitHub trending",
        targets=["https://github.com/trending"],
        desired_fields=["name", "description", "url"],
        output_format="json",
    )
    _, _, build_result, strategy_decision, runner_result, cleaning_result, _ = (
        await orchestrator.run_full_pipeline(request)
    )

    # Must not crash
    assert runner_result.status in {"ok", "partial", "error"}, (
        f"GitHub runner crashed with status={runner_result.status!r}"
    )
    # Pipeline should have produced a runtime decision
    assert build_result.config.runtime_mode in {"http", "browser", "hybrid", "api"}, (
        f"Unexpected runtime_mode={build_result.config.runtime_mode!r}"
    )


# ═══════════════════════════════════════════════════════════════
#  TIER 3 — HARD
#  Aggressive anti-bot or login walls.
#  We test: probe-level handling + correct domain classification.
#  We do NOT run Playwright without proxies — it's pointless.
# ═══════════════════════════════════════════════════════════════

# --- Sub-helpers for hard-tier classification tests (no network) ----

def _exploration_for(url: str, *, anti_bot_hint: bool = True) -> object:
    """Build an exploration result using a synthetic probe (no HTTP)."""
    evaluation = _stub_evaluation(url)
    probe = TargetProbeResult(
        url=url,
        status_code=200,
        is_html=True,
        anti_bot_hint=anti_bot_hint,
    )
    return build_target_exploration(evaluation, probe)


# ── Amazon ──────────────────────────────────────────────────────

def test_hard_amazon_classified_as_known_antibot() -> None:
    """amazon.com must be identified as known_antibot_domain with browser_first mode."""
    exploration = _exploration_for("https://www.amazon.com/s?k=laptop")
    assert "known_antibot_domain" in exploration.blockers, (
        f"Expected known_antibot_domain blocker, got: {exploration.blockers}"
    )
    assert exploration.recommended_extraction_mode == "browser_first", (
        f"Expected browser_first, got: {exploration.recommended_extraction_mode}"
    )
    assert any("KNOWN HARD DOMAIN" in n for n in exploration.extraction_path_notes), (
        "Expected KNOWN HARD DOMAIN note"
    )


def test_hard_amazon_official_api_mentioned() -> None:
    profile = lookup_hard_domain("https://www.amazon.com/dp/B09XYZ")
    assert profile is not None
    assert profile.has_official_api
    assert "Amazon Product Advertising API" in profile.official_api_name


@pytest.mark.slow_external
@pytest.mark.timeout(60)
async def test_hard_amazon_probe_does_not_crash() -> None:
    """
    Probe amazon.com — may return 200 (robot page), 503, or redirect.
    Important: no unhandled exception; anti_bot_hint should be set.
    """
    result = await probe_url("https://www.amazon.com/s?k=laptop&ref=nb_sb_noss")
    # probe must return a TargetProbeResult, not raise
    assert result is not None
    assert result.url or result.final_url
    # If we got blocked (403/503/robot page) that's normal and expected
    if result.status_code in (403, 503, 429):
        assert result.anti_bot_hint is True, (
            f"Expected anti_bot_hint=True for status {result.status_code}"
        )


# ── LinkedIn ─────────────────────────────────────────────────────

def test_hard_linkedin_classified_as_manual_review() -> None:
    """linkedin.com needs login — must be manual_review_needed."""
    exploration = _exploration_for("https://www.linkedin.com/jobs/search/?keywords=python")
    assert "known_antibot_domain" in exploration.blockers
    assert exploration.recommended_extraction_mode == "manual_review_needed", (
        f"Expected manual_review_needed, got: {exploration.recommended_extraction_mode}"
    )


@pytest.mark.slow_external
@pytest.mark.timeout(60)
async def test_hard_linkedin_probe_does_not_crash() -> None:
    result = await probe_url("https://www.linkedin.com/jobs/")
    assert result is not None
    # LinkedIn commonly returns 999, 429, or redirects to login
    # All are valid outcomes — no crash is what we test
    assert result.status_code is not None or result.error is not None


# ── Instagram ────────────────────────────────────────────────────

def test_hard_instagram_classified_correctly() -> None:
    exploration = _exploration_for("https://www.instagram.com/explore/")
    assert "known_antibot_domain" in exploration.blockers
    assert exploration.recommended_extraction_mode == "manual_review_needed"


@pytest.mark.slow_external
@pytest.mark.timeout(60)
async def test_hard_instagram_probe_does_not_crash() -> None:
    result = await probe_url("https://www.instagram.com/explore/")
    assert result is not None


# ── Airbnb ───────────────────────────────────────────────────────

def test_hard_airbnb_classified_as_browser_first() -> None:
    """Airbnb is hard but doesn't have an official API — browser_first."""
    exploration = _exploration_for("https://www.airbnb.com/s/London/homes")
    assert "known_antibot_domain" in exploration.blockers
    assert exploration.recommended_extraction_mode == "browser_first", (
        f"Expected browser_first, got: {exploration.recommended_extraction_mode}"
    )
    profile = lookup_hard_domain("https://www.airbnb.com/s/London/homes")
    assert profile is not None
    assert not profile.has_official_api


# ── Booking.com ──────────────────────────────────────────────────

def test_hard_booking_classified_correctly() -> None:
    exploration = _exploration_for("https://www.booking.com/searchresults.html?ss=Paris")
    assert "known_antibot_domain" in exploration.blockers
    assert exploration.recommended_extraction_mode == "browser_first"


# ── eBay ─────────────────────────────────────────────────────────

def test_hard_ebay_classified_as_browser_first() -> None:
    """
    eBay uses Akamai EdgeSuite bot protection — HTTP returns 503, Playwright
    without proxies gets Access Denied.  Must be classified as browser_first
    with known_antibot_domain, same as Amazon/Airbnb.
    """
    for url in [
        "https://www.ebay.de/sch/i.html?_nkw=samsung",
        "https://www.ebay.com/sch/i.html?_nkw=iphone",
        "https://www.ebay.co.uk/sch/i.html?_nkw=laptop",
        "https://www.ebay.fr/sch/i.html?_nkw=samsung",
    ]:
        profile = lookup_hard_domain(url)
        assert profile is not None, f"eBay URL {url} should be in hard domain list"
        assert "known_antibot_domain" in profile.blocker_types, (
            f"Expected known_antibot_domain in blocker_types for {url}"
        )
        assert profile.extraction_mode == "browser_first", (
            f"Expected browser_first for {url}, got {profile.extraction_mode!r}"
        )
        assert profile.has_official_api, f"Expected eBay Browse API to be noted for {url}"


def test_hard_ebay_exploration_classified_correctly() -> None:
    exploration = _exploration_for("https://www.ebay.de/sch/i.html?_nkw=samsung")
    assert "known_antibot_domain" in exploration.blockers, (
        f"Expected known_antibot_domain in blockers, got: {exploration.blockers}"
    )
    assert exploration.recommended_extraction_mode == "browser_first", (
        f"Expected browser_first, got: {exploration.recommended_extraction_mode}"
    )


# ── Cross-tier sanity: easy sites must NOT be flagged as hard ────

def test_easy_sites_not_in_hard_domain_list() -> None:
    easy_urls = [
        "https://books.toscrape.com/",
        "https://quotes.toscrape.com/",
        "https://www.scrapethissite.com/pages/simple/",
        "https://dummyjson.com/products",
        "https://pokeapi.co/api/v2/pokemon",
    ]
    for url in easy_urls:
        profile = lookup_hard_domain(url)
        assert profile is None, (
            f"Easy site {url} should NOT be in hard domain list, but found: {profile}"
        )


def test_medium_sites_not_in_hard_domain_list() -> None:
    medium_urls = [
        "https://news.ycombinator.com/",
        "https://en.wikipedia.org/wiki/Web_scraping",
        "https://github.com/trending",
    ]
    for url in medium_urls:
        profile = lookup_hard_domain(url)
        assert profile is None, (
            f"Medium site {url} should NOT be in hard domain list, but found: {profile}"
        )
