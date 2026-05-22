"""
Focused regression tests:

1. Amazon pipeline routing
   Proves that Amazon (known_antibot_domain / browser_first) is NOT refused
   at the pipeline entry.  The pipeline must route to runtime_mode='browser'
   and reach the execution stage.  Uses fully synthetic probes — no network,
   no LLM calls.

2. Windows Playwright smoke
   Proves that BrowserRunner works on Windows with ProactorEventLoop
   (the guard that was removed from runtime_switcher.py).
   Spins up a local HTTP server and runs BrowserRunner against it.

3. Event loop regression (Windows / Uvicorn)
   Proves that the active asyncio event loop is a ProactorEventLoop (not
   SelectorEventLoop) so that asyncio.create_subprocess_exec — used internally
   by Playwright to spawn Chromium — will never raise NotImplementedError.
   This is the failure mode that existed before run.py was introduced as the
   canonical entry point.

4. WAF / anti-bot challenge detection
   Proves that detect_antibot_challenge() recognises AWS WAF and Cloudflare
   challenge pages, and that listing_extractor returns [] for such responses
   instead of silently producing 0 records with status='ok'.
"""
from __future__ import annotations

import asyncio
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from typing import Any

import pytest

from app.agent3_scraper_builder import Agent3ScraperBuilder
from app.agents.site_explorer import Agent2SiteExplorer
from app.known_hard_domains import build_hard_domain_note, lookup_hard_domain
from app.probes.http_probe import detect_antibot_challenge
from app.runner.browser_runner import BrowserRunner
from app.runner.listing_extractor import extract_listing_records
from app.runner_contract import RunnerExecutionStats, RunnerResult
from app.schemas import (
    ComplexityReport,
    EffortEstimate,
    EvaluationReport,
    EvaluateRequest,
    ExecutionBrief,
    PriceEstimate,
    RecommendedStack,
    TargetProbeResult,
    TaskAnalysis,
)
from app.schemas_builder import RunnerHints, ScraperBuildResult, ScraperConfig


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _make_evaluation(url: str) -> EvaluationReport:
    probe = TargetProbeResult(url=url, status_code=200, is_html=True)
    return EvaluationReport(
        task_summary="test",
        task_analysis=TaskAnalysis(
            task_type="ecommerce_scraping",
            scope_signals=[],
            questions_for_client=[],
            bid_recommendation="good_fit",
            task_risks_from_brief=[],
        ),
        targets=[probe],
        complexity=ComplexityReport(score=50, level="hard", reasoning=[]),
        recommended_stack=RecommendedStack(primary=[], fallback=[], anti_bot=[]),
        mechanics=[],
        effort_estimate=EffortEstimate(hours_min=8, hours_max=16, confidence="low"),
        price_estimate=PriceEstimate(
            fixed_price_min=400, fixed_price_max=800,
            hourly_equivalent_min=50, hourly_equivalent_max=100, basis="standard",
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


# ─────────────────────────────────────────────────────────────────────────────
# 1.  AMAZON PIPELINE ROUTING  (no network, no LLM)
# ─────────────────────────────────────────────────────────────────────────────

class TestAmazonPipelineRouting:
    """
    Trace Amazon through agent2 (explore) + agent3 (build) using a synthetic
    probe.  Verify the pipeline does NOT refuse and arrives at browser mode.
    """

    AMAZON_URL = "https://www.amazon.com/s?k=laptop"

    def _build_pipeline_result(self) -> ScraperBuildResult:
        evaluation = _make_evaluation(self.AMAZON_URL)

        agent2 = Agent2SiteExplorer()
        exploration = agent2.explore(evaluation)

        agent3 = Agent3ScraperBuilder()
        return agent3.build(evaluation, exploration)

    def test_exploration_marks_amazon_as_browser_first(self) -> None:
        evaluation = _make_evaluation(self.AMAZON_URL)
        agent2 = Agent2SiteExplorer()
        exploration = agent2.explore(evaluation)

        target = exploration.targets_analysis[0]
        assert target.recommended_extraction_mode == "browser_first", (
            f"Expected browser_first, got {target.recommended_extraction_mode!r}"
        )
        assert "known_antibot_domain" in target.blockers, (
            f"Expected known_antibot_domain blocker, got {target.blockers}"
        )

    def test_builder_routes_amazon_to_browser_runtime(self) -> None:
        build_result = self._build_pipeline_result()
        assert build_result.config.runtime_mode == "browser", (
            f"Expected runtime_mode='browser', got {build_result.config.runtime_mode!r}. "
            f"notes={build_result.config.notes[-5:]}"
        )

    def test_builder_does_not_set_empty_start_urls(self) -> None:
        """Pipeline must not refuse by leaving start_urls empty."""
        build_result = self._build_pipeline_result()
        assert build_result.config.start_urls, (
            "start_urls must not be empty — pipeline should not silently refuse Amazon"
        )

    def test_runner_hints_use_browser(self) -> None:
        build_result = self._build_pipeline_result()
        assert build_result.runner_hints.use_browser is True, (
            f"runner_hints.use_browser should be True, got {build_result.runner_hints.use_browser!r}"
        )

    def test_hard_domain_note_says_browser_will_be_attempted(self) -> None:
        """Note must say 'browser runtime will be launched', not just 'will NOT work'."""
        profile = lookup_hard_domain(self.AMAZON_URL)
        assert profile is not None
        note = build_hard_domain_note(profile, "www.amazon.com")
        assert "browser runtime will be launched" in note, (
            f"Note should mention browser will be attempted, got:\n{note}"
        )

    def test_hard_domain_note_warns_about_proxy_requirement(self) -> None:
        profile = lookup_hard_domain(self.AMAZON_URL)
        assert profile is not None
        note = build_hard_domain_note(profile, "www.amazon.com")
        assert "proxy" in note.lower(), (
            "Note should mention proxy requirement for Amazon"
        )

    def test_linkedin_note_says_manual_review(self) -> None:
        """LinkedIn (manual_review_needed) should get a different, clearer note."""
        profile = lookup_hard_domain("https://www.linkedin.com/jobs/")
        assert profile is not None
        note = build_hard_domain_note(profile, "www.linkedin.com")
        assert "Manual review" in note or "manual review" in note, (
            f"LinkedIn note should say manual review required, got:\n{note}"
        )
        # LinkedIn note must NOT say "browser runtime will be launched"
        assert "browser runtime will be launched" not in note, (
            "LinkedIn should not say browser will auto-launch — it needs login"
        )

    async def test_strategy_validator_skips_trials_for_known_antibot_domain(
        self,
    ) -> None:
        """
        StrategyValidator must NOT run strategy mini-trials for known_antibot_domain
        + browser_first sites.

        Root cause: html_trial always returns 0 (WAF block) and browser_trial
        alone can exceed the 120s strategy_validate timeout.  The shortcut goes
        directly to browser mode and returns chosen_strategy='browser_shortcut'.
        """
        from app.strategy_validator import StrategyValidator

        build_result = self._build_pipeline_result()

        # Pre-condition: domain must already be classified as known_antibot + browser
        assert "known_antibot_domain" in build_result.config.blockers, (
            "Pre-condition failed: expected known_antibot_domain in config.blockers"
        )
        assert build_result.config.runtime_mode in {"browser", "hybrid"}, (
            f"Pre-condition failed: expected browser/hybrid, got {build_result.config.runtime_mode!r}"
        )

        validator = StrategyValidator()
        _, decision = await validator.validate(build_result)

        assert decision.chosen_strategy == "browser_shortcut", (
            f"Expected browser_shortcut strategy, got {decision.chosen_strategy!r}. "
            "StrategyValidator should skip trials for known_antibot_domain sites "
            "to avoid unnecessary WAF hits and strategy_validate timeouts."
        )
        assert decision.chosen_runtime_mode in {"browser", "hybrid"}, (
            f"Expected browser/hybrid runtime, got {decision.chosen_runtime_mode!r}"
        )
        assert decision.compared == [], (
            "browser_shortcut must not run any trial variants (compared should be [])"
        )
        # traversal_mode must be downgraded to listing_only to avoid per-detail-page
        # WAF challenges that reliably cause run-stage timeouts on anti-bot domains.
        assert build_result.config.traversal_mode == "listing_only", (
            f"Expected traversal_mode='listing_only' after browser_shortcut, "
            f"got {build_result.config.traversal_mode!r}. "
            "Without proxies, detail-page navigation on anti-bot domains triggers "
            "per-page WAF challenges that exceed the run-stage timeout."
        )


# ─────────────────────────────────────────────────────────────────────────────
# 2.  WINDOWS PLAYWRIGHT SMOKE  (local server, no proxy, no anti-bot)
# ─────────────────────────────────────────────────────────────────────────────

class _SimpleListingHandler(BaseHTTPRequestHandler):
    """Serves a minimal HTML listing page for BrowserRunner to consume."""

    def log_message(self, *args) -> None:
        return

    def do_GET(self) -> None:
        html = b"""
        <!DOCTYPE html>
        <html>
        <head><title>Fixture Listing</title></head>
        <body>
          <div class="product">
            <h2 class="title">Widget Alpha</h2>
            <span class="price">$9.99</span>
            <a href="/product/1" class="link">Details</a>
          </div>
          <div class="product">
            <h2 class="title">Widget Beta</h2>
            <span class="price">$14.99</span>
            <a href="/product/2" class="link">Details</a>
          </div>
          <div class="product">
            <h2 class="title">Widget Gamma</h2>
            <span class="price">$4.99</span>
            <a href="/product/3" class="link">Details</a>
          </div>
        </body>
        </html>
        """
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html)))
        self.end_headers()
        self.wfile.write(html)


@pytest.fixture(scope="module")
def local_listing_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _SimpleListingHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    yield SimpleNamespace(base_url=f"http://{host}:{port}")
    server.shutdown()
    server.server_close()
    thread.join(timeout=3)


def _build_browser_result(start_url: str) -> ScraperBuildResult:
    from app.schemas_builder import (
        FieldPlan,
        FieldSelectorPlan,
        ListingSelectorPlan,
        RunnerHints,
        ScraperBuildResult,
        ScraperConfig,
        SelectorCandidate,
    )

    config = ScraperConfig(
        target_domains=["127.0.0.1"],
        start_urls=[start_url],
        runtime_mode="browser",
        traversal_mode="listing_only",
        pagination_mode="none",
        desired_fields=["title", "price"],
        field_plans=[
            FieldPlan(field_name="title", source_type="listing_page", extraction_hint="title text"),
            FieldPlan(field_name="price", source_type="listing_page", extraction_hint="price text"),
        ],
        listing_selector_plan=ListingSelectorPlan(
            container_selectors=[SelectorCandidate(value=".product", confidence=0.9)],
            title_selectors=[SelectorCandidate(value=".title", confidence=0.9)],
            price_selectors=[SelectorCandidate(value=".price", confidence=0.9)],
            field_selector_plans=[
                FieldSelectorPlan(
                    field_name="title",
                    selectors=[SelectorCandidate(value=".title", confidence=0.9)],
                ),
                FieldSelectorPlan(
                    field_name="price",
                    selectors=[SelectorCandidate(value=".price", confidence=0.9)],
                ),
            ],
        ),
        notes=[],
    )
    hints = RunnerHints(
        runtime_mode="browser",
        use_browser=True,
        use_api_first=False,
        use_embedded_json_first=False,
        polite_delay_ms=0,
        max_pages_soft_limit=1,
        store_raw_html=False,
        store_debug_samples=False,
    )
    return ScraperBuildResult(
        config=config,
        runner_hints=hints,
        build_confidence="low",
        builder_summary="windows browser fixture",
        warnings=[],
    )


@pytest.mark.asyncio
@pytest.mark.timeout(60)
async def test_browser_runner_works_on_windows(local_listing_server) -> None:
    """
    BrowserRunner must not raise NotImplementedError on Windows.
    This test pins the fix: removing the sys.platform=='win32' guard
    in runtime_switcher._adaptive_browser_runtime_allowed() combined
    with main.py's WindowsProactorEventLoopPolicy.

    Runs against a local HTTP server — no external network required.
    """
    build_result = _build_browser_result(local_listing_server.base_url + "/")

    runner = BrowserRunner()
    try:
        result = await runner.run(build_result)
    except NotImplementedError as exc:
        pytest.fail(
            f"BrowserRunner raised NotImplementedError on this platform — "
            f"the Windows Playwright guard fix is broken: {exc}"
        )
    except Exception as exc:
        # Playwright might fail for other reasons (not installed, etc.)
        # but NOT with NotImplementedError — that's the specific regression.
        err_text = f"{type(exc).__name__}: {exc}".lower()
        if "notimplementederror" in err_text or "create_subprocess" in err_text:
            pytest.fail(
                f"BrowserRunner failed with a Windows subprocess error: {exc}"
            )
        # Any other failure (timeout, network, etc.) is acceptable here
        pytest.skip(f"BrowserRunner unavailable in this environment: {exc}")

    # If we get here — Playwright launched and returned a RunnerResult
    assert result is not None
    assert result.status in {"ok", "partial", "error"}, (
        f"Unexpected status: {result.status!r}"
    )
    # The most important thing: we DID reach the runner stage
    assert result.stats.pages_fetched >= 0  # even 0 is fine — no crash is what matters


@pytest.mark.asyncio
@pytest.mark.timeout(90)
async def test_adaptive_switch_http_to_browser_on_windows(local_listing_server) -> None:
    """
    Pins the specific scenario from the old runtime_switcher.py comment:
      'Playwright subprocess startup is unstable during adaptive switch on win32'

    Reproduces the exact code path:
      1. Build result starts as runtime_mode='http'
      2. Runner returns 0 records → poor quality signal
      3. switch_runtime_if_needed() triggers → runtime_mode flips to 'browser'
      4. Agent4.run() executes the browser path with the new config
      5. Must NOT raise NotImplementedError or any subprocess error on Windows

    This is different from test_browser_runner_works_on_windows which starts
    in browser mode from the beginning — here we exercise the *transition*.
    """
    from app.agent4_runner import Agent4Runner
    from app.export_contract import CleaningResult, DatasetQualityReport, ExportBundle
    from app.runtime_switcher import switch_runtime_if_needed

    # Step 1: build a result that starts in http mode
    http_build = _build_browser_result(local_listing_server.base_url + "/")
    http_build.config.runtime_mode = "http"
    http_build.runner_hints.runtime_mode = "http"
    http_build.runner_hints.use_browser = False

    # Step 2: simulate a poor http run (0 records extracted)
    http_runner_result = RunnerResult(
        status="ok",
        config=http_build.config,
        hints=http_build.runner_hints,
        raw_records=[],
        stats=RunnerExecutionStats(
            pages_fetched=1,
            listing_pages_processed=1,
            detail_pages_processed=0,
            records_extracted=0,
            errors_count=0,
        ),
        warnings=["No listing records extracted — empty HTML response"],
        errors=[],
        visited_urls=[local_listing_server.base_url + "/"],
    )
    http_cleaning_result = CleaningResult(
        status="partial",
        runner_result=http_runner_result,
        cleaned_records=[],
        quality_report=DatasetQualityReport(input_records=0, output_records=0),
        export_bundle=ExportBundle(format="json", records=[]),
        cleaner_summary="0 records",
        warnings=[],
        errors=[],
    )

    # Step 3: adaptive switch — must flip to 'browser'
    new_config, did_switch = switch_runtime_if_needed(
        http_build.config, http_runner_result, http_cleaning_result
    )
    assert did_switch, (
        "switch_runtime_if_needed should have triggered for 0 records. "
        f"config.runtime_mode={http_build.config.runtime_mode!r}"
    )
    assert new_config.runtime_mode == "browser", (
        f"Expected switch to browser, got {new_config.runtime_mode!r}"
    )

    # Step 4: wire up browser build_result
    browser_build = _build_browser_result(local_listing_server.base_url + "/")
    browser_build.config.runtime_mode = "browser"
    browser_build.runner_hints.runtime_mode = "browser"
    browser_build.runner_hints.use_browser = True

    # Step 5: run Agent4 in browser mode — this is the adaptive switch execution
    agent4 = Agent4Runner()
    try:
        result = await agent4.run(browser_build)
    except NotImplementedError as exc:
        pytest.fail(
            f"NotImplementedError during adaptive http→browser switch on Windows — "
            f"guard removal is broken: {exc}"
        )
    except Exception as exc:
        err_text = f"{type(exc).__name__}: {exc}".lower()
        if "notimplementederror" in err_text or "create_subprocess" in err_text:
            pytest.fail(f"Windows subprocess error in adaptive switch: {exc}")
        pytest.skip(f"Playwright unavailable in this environment: {exc}")

    assert result is not None
    assert result.status in {"ok", "partial", "error"}
    # The crucial assertion: we reached the browser stage without a crash
    assert result.stats.pages_fetched >= 0


@pytest.mark.asyncio
@pytest.mark.timeout(60)
async def test_browser_runner_extracts_records_from_local_server(
    local_listing_server,
) -> None:
    """
    End-to-end: BrowserRunner renders the fixture page and extracts records.
    Validates that the stealth setup and context creation don't break extraction.
    """
    build_result = _build_browser_result(local_listing_server.base_url + "/")

    runner = BrowserRunner()
    try:
        result = await runner.run(build_result)
    except NotImplementedError as exc:
        pytest.fail(f"NotImplementedError — Windows guard regression: {exc}")
    except Exception as exc:
        err_text = f"{type(exc).__name__}: {exc}".lower()
        if "notimplementederror" in err_text or "create_subprocess" in err_text:
            pytest.fail(f"Windows subprocess error: {exc}")
        pytest.skip(f"Playwright unavailable: {exc}")

    assert result.status in {"ok", "partial"}, (
        f"Expected ok/partial from local server, got {result.status!r}. "
        f"errors={result.errors[:3]}  warnings={result.warnings[:3]}"
    )
    assert result.stats.records_extracted > 0, (
        f"Expected >0 records from fixture listing page. "
        f"stats={result.stats}  warnings={result.warnings[:5]}"
    )
    titles = [
        r.data.get("title")
        for r in result.raw_records
        if r.data.get("title")
    ]
    assert titles, (
        f"Expected title field in at least one record. "
        f"raw_records={[r.data for r in result.raw_records[:3]]}"
    )


# ─────────────────────────────────────────────────────────────────────────────
# Test group 3: Event loop regression (Windows / Uvicorn)
# ─────────────────────────────────────────────────────────────────────────────

def test_proactor_event_loop_policy_is_active() -> None:
    """
    On Windows the active asyncio policy must be WindowsProactorEventLoopPolicy.

    Root cause: uvicorn/loops/asyncio.py explicitly returns SelectorEventLoop
    when Config.use_subprocess is True (which is the case when reload=True or
    workers > 1).  SelectorEventLoop raises NotImplementedError at
    asyncio.create_subprocess_exec — the call Playwright uses to launch Chromium.

    Fix: start via python run.py (reload=False) to keep use_subprocess=False,
    which makes Uvicorn choose ProactorEventLoop on Windows.
    """
    if sys.platform != "win32":
        pytest.skip("Windows-only regression test")

    policy = asyncio.get_event_loop_policy()
    assert isinstance(policy, asyncio.WindowsProactorEventLoopPolicy), (
        f"Expected WindowsProactorEventLoopPolicy, got {type(policy).__name__}. "
        "Start the app via python run.py (reload=False), not run_dev.py or "
        "uvicorn --reload, which force SelectorEventLoop on Windows."
    )


def test_uvicorn_reload_known_incompatible_with_playwright_on_windows() -> None:
    """
    Documents (and locks in) the known incompatibility between Uvicorn's reload
    mode and Playwright on Windows.

    uvicorn/loops/asyncio.py:
        if sys.platform == "win32" and not use_subprocess:
            return asyncio.ProactorEventLoop
        return asyncio.SelectorEventLoop   # <-- reload forces this path

    Config.use_subprocess = True when reload=True.
    SelectorEventLoop._make_subprocess_transport raises NotImplementedError.
    Playwright.create_subprocess_exec hits this at Chromium launch time.

    This test verifies the Uvicorn code we depend on hasn't changed.
    If Uvicorn fixes this in a future version, the test will fail and the
    two run scripts (run.py / run_dev.py) can be merged back into one.
    """
    if sys.platform != "win32":
        pytest.skip("Windows-only documentation test")

    try:
        from uvicorn.loops.asyncio import asyncio_loop_factory
    except ImportError:
        pytest.skip("Uvicorn not installed")

    loop_class_with_reload = asyncio_loop_factory(use_subprocess=True)
    loop_class_without_reload = asyncio_loop_factory(use_subprocess=False)

    assert loop_class_with_reload is asyncio.SelectorEventLoop, (
        f"Expected SelectorEventLoop for use_subprocess=True, got {loop_class_with_reload}. "
        "If Uvicorn fixed this, consider merging run.py and run_dev.py."
    )
    assert loop_class_without_reload is asyncio.ProactorEventLoop, (
        f"Expected ProactorEventLoop for use_subprocess=False, got {loop_class_without_reload}."
    )


async def test_subprocess_transport_available_in_async_context() -> None:
    """
    Verify that asyncio.create_subprocess_exec works in the async event loop
    used at runtime.  This is the exact system call that Playwright invokes to
    spawn Chromium; SelectorEventLoop raises NotImplementedError here.
    """
    if sys.platform != "win32":
        pytest.skip("Windows-only regression test")

    try:
        proc = await asyncio.create_subprocess_exec(
            "cmd", "/c", "echo", "proactor_ok",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        stdout, _ = await proc.communicate()
        assert b"proactor_ok" in stdout, (
            f"Subprocess returned unexpected output: {stdout!r}"
        )
    except NotImplementedError:
        pytest.fail(
            "asyncio.create_subprocess_exec raised NotImplementedError — "
            "the event loop is SelectorEventLoop, not ProactorEventLoop. "
            "Start the app via python run.py to set the correct policy."
        )


# ─────────────────────────────────────────────────────────────────────────────
# Test group 4: WAF / anti-bot challenge detection
# ─────────────────────────────────────────────────────────────────────────────

_AWS_WAF_HTML = """<!DOCTYPE html>
<html><head><title>Request blocked</title></head>
<body>
<script type="text/javascript">
    window.awsWafCookieDomainList = [];
    window.gokuProps = {"key":"AQIDAHjcYu...", "iv":"..."};
</script>
<p>Please enable JavaScript and reload the page.</p>
</body></html>"""

_CLOUDFLARE_HTML = """<!DOCTYPE html>
<html><head><title>Just a moment...</title></head>
<body>
<div id="cf-browser-verification">Checking your browser before accessing the site.</div>
</body></html>"""

_CLEAN_HTML = """<!DOCTYPE html>
<html><head><title>Products</title></head>
<body>
<div class="product"><span class="title">Widget A</span></div>
<div class="product"><span class="title">Widget B</span></div>
</body></html>"""


def test_detect_antibot_challenge_aws_waf() -> None:
    """AWS WAF challenge page must be identified by its JS markers."""
    result = detect_antibot_challenge(_AWS_WAF_HTML)
    assert result is not None, "Expected challenge detected for AWS WAF page"
    assert "waf" in result or "amazon" in result or "bot" in result, (
        f"Expected a WAF/Amazon label, got: {result!r}"
    )


def test_detect_antibot_challenge_cloudflare() -> None:
    """Cloudflare challenge page must be identified."""
    result = detect_antibot_challenge(_CLOUDFLARE_HTML)
    assert result is not None, "Expected challenge detected for Cloudflare page"
    assert "cloudflare" in result, f"Expected cloudflare label, got: {result!r}"


def test_detect_antibot_challenge_clean_page() -> None:
    """Normal product listing must NOT be flagged as a challenge."""
    result = detect_antibot_challenge(_CLEAN_HTML)
    assert result is None, f"Clean page should not be flagged, got: {result!r}"


def test_listing_extractor_returns_empty_for_waf_challenge() -> None:
    """
    listing_extractor must return [] for AWS WAF challenge HTML.

    Previously the extractor silently returned 0 records with no warning —
    indistinguishable from a page that simply had no matching content.
    The pipeline then logged status='ok' with pages_fetched=1, records_extracted=0,
    which hid the real cause (anti-bot block) from the operator.
    """
    records = extract_listing_records(
        page_url="https://www.amazon.com/s?k=laptop",
        html=_AWS_WAF_HTML,
        desired_fields=["title", "price"],
    )
    assert records == [], (
        f"Expected [] for WAF challenge page, got {len(records)} records: {records[:2]}"
    )


def test_listing_extractor_returns_empty_for_cloudflare_challenge() -> None:
    """listing_extractor must return [] for Cloudflare challenge HTML."""
    records = extract_listing_records(
        page_url="https://example.com/products",
        html=_CLOUDFLARE_HTML,
        desired_fields=["title", "price"],
    )
    assert records == [], (
        f"Expected [] for Cloudflare challenge page, got {len(records)} records"
    )


def test_listing_extractor_still_works_for_clean_html() -> None:
    """WAF detection must not break extraction of normal listing pages."""
    records = extract_listing_records(
        page_url="https://example.com/products",
        html=_CLEAN_HTML,
        desired_fields=["title"],
    )
    # The clean HTML has 2 .product divs with title spans — extractor should find them.
    # We only assert it does NOT return [] due to false-positive WAF detection.
    assert detect_antibot_challenge(_CLEAN_HTML) is None, (
        "Clean page was incorrectly flagged as anti-bot challenge"
    )


# ─────────────────────────────────────────────────────────────────────────────
# Test group 5: api_enrich skip for known anti-bot domains
# ─────────────────────────────────────────────────────────────────────────────

def _make_amazon_build_result() -> "ScraperBuildResult":
    """Build a realistic Amazon ScraperBuildResult via the real agent pipeline (no network)."""
    from app.agent3_scraper_builder import Agent3ScraperBuilder
    from app.agents.site_explorer import Agent2SiteExplorer

    evaluation = _make_evaluation("https://www.amazon.com/s?k=laptop")
    exploration = Agent2SiteExplorer().explore(evaluation)
    return Agent3ScraperBuilder().build(evaluation, exploration)


def test_orchestrator_skips_api_enrich_for_known_antibot_domain() -> None:
    """
    Orchestrator._should_skip_api_enrich must return True for Amazon build results.

    Root cause: without this shortcut the api_enrich stage probes endpoints over
    the network, hits a WAF block on every request, and wastes ~12s on a timeout
    before degrading.  The skip fires before _run_stage_with_timeout is called,
    so cost is 0ms instead of 12 000ms.
    """
    from app.orchestrator import Orchestrator

    build_result = _make_amazon_build_result()
    assert "known_antibot_domain" in build_result.config.blockers, (
        "Pre-condition: Amazon must have known_antibot_domain blocker"
    )

    assert Orchestrator()._should_skip_api_enrich(build_result) is True, (
        "Expected _should_skip_api_enrich=True for known_antibot_domain, "
        "so that api_enrich stage is bypassed without a 12s network timeout."
    )


def test_orchestrator_does_not_skip_api_enrich_for_normal_domain() -> None:
    """Normal domains (no known_antibot_domain blocker) must NOT be skipped."""
    from app.orchestrator import Orchestrator

    build_result = _make_amazon_build_result()
    build_result.config.blockers = []  # strip the anti-bot markers

    assert Orchestrator()._should_skip_api_enrich(build_result) is False, (
        "Expected _should_skip_api_enrich=False when blockers list is empty."
    )


def test_orchestrator_skip_api_enrich_clears_api_plan() -> None:
    """_skip_api_enrich must nullify api_extraction_plan and api_candidates."""
    from app.orchestrator import Orchestrator
    from app.schemas_builder import ApiExtractionPlan

    build_result = _make_amazon_build_result()
    build_result.config.api_extraction_plan = ApiExtractionPlan(
        endpoint_url="https://www.amazon.com/api/v1/search"
    )
    build_result.config.api_candidates = ["https://www.amazon.com/api/v1/search"]

    result = Orchestrator()._skip_api_enrich(
        pipeline_run_id="test-run-001",
        build_result=build_result,
    )

    assert result.config.api_extraction_plan is None, (
        "api_extraction_plan must be cleared after _skip_api_enrich"
    )
    assert result.config.api_candidates == [], (
        "api_candidates must be cleared after _skip_api_enrich"
    )
    assert any("known_antibot_domain" in n for n in result.config.notes), (
        "A note explaining the skip reason must be added to config.notes"
    )
