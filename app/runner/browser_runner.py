from __future__ import annotations

import random
from urllib.parse import urlparse

from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright

from app.runner.pagination_fetcher import find_next_page_url
from app.runner.listing_extractor import extract_listing_records
from app.runner.detail_extractor import enrich_record_from_detail_html
from app.runner_contract import RawRecord, RunnerExecutionStats, RunnerResult
from app.runner.http_client import _parse_pool
from app.schemas_builder import ScraperBuildResult
from app.config import settings

try:
    from playwright_stealth import Stealth as _Stealth
    _STEALTH_INSTANCE = _Stealth()
    _STEALTH_AVAILABLE = True
except Exception:
    _STEALTH_INSTANCE = None  # type: ignore[assignment]
    _STEALTH_AVAILABLE = False


def _build_playwright_proxy(proxy_url: str) -> dict | None:
    """Parse a proxy URL (possibly with embedded credentials) into a Playwright proxy dict."""
    if not proxy_url:
        return None
    parsed = urlparse(proxy_url)
    server = f"{parsed.scheme}://{parsed.hostname}"
    if parsed.port:
        server += f":{parsed.port}"
    result: dict = {"server": server}
    if parsed.username:
        result["username"] = parsed.username
    if parsed.password:
        result["password"] = parsed.password
    return result


def _choose_browser_proxy() -> dict | None:
    if not settings.proxy_rotation_enabled:
        return None
    pool = _parse_pool(settings.proxy_list)
    if not pool:
        return None
    return _build_playwright_proxy(random.choice(pool))


class BrowserRunner:
    """
    Browser fallback v2.

    Strategy:
    - render listing pages in Playwright
    - extract records from rendered HTML
    - paginate using existing pagination detector
    - optionally render detail pages too
    - reuse the existing HTML extraction pipeline as much as possible

    v2 improvements:
    - hard cap for detail traversal
    - hard cap for output records
    - safer stop conditions for full runs
    """

    async def _render_page(self, page, url: str) -> tuple[str, str]:
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)

        try:
            await page.wait_for_load_state("networkidle", timeout=5000)
        except PlaywrightTimeoutError:
            pass

        selectors = [
            ".quote",
            ".product",
            ".card",
            "article",
            ".item",
        ]

        for sel in selectors:
            try:
                await page.wait_for_selector(sel, timeout=2000)
                break
            except PlaywrightTimeoutError:
                continue

        await page.wait_for_timeout(800)

        html = await page.content()
        final_url = page.url
        return final_url, html

    def _apply_record_diagnostics(self, stats: RunnerExecutionStats, record: dict) -> None:
        source = str(record.get("_diagnostic_source") or "").strip().lower()

        if source == "selector":
            stats.selector_used_count += 1
        elif source == "json_ld":
            stats.json_ld_used_count += 1
        elif source == "embedded_json":
            stats.embedded_json_used_count += 1
        elif source == "table":
            stats.table_used_count += 1
        elif source == "heuristic":
            stats.heuristic_used_count += 1

    def _compute_max_detail_pages(self, build_result: ScraperBuildResult) -> int:
        config = build_result.config
        hints = build_result.runner_hints

        if config.traversal_mode != "listing_then_detail":
            return 0

        desired_fields = {str(x).lower() for x in (config.desired_fields or [])}
        long_text_fields = {
            "description",
            "content",
            "body",
            "text",
            "details",
            "specifications",
            "specs",
            "bio",
            "about",
            "full_description",
        }
        needs_detail_heavily = bool(desired_fields & long_text_fields)

        if hints.max_pages_soft_limit <= 2:
            return 20 if needs_detail_heavily else 10

        base = hints.max_pages_soft_limit * (8 if needs_detail_heavily else 4)
        base = max(40, base)

        return min(base, settings.runtime_budget_max_detail_pages)

    def _compute_max_output_records(self, build_result: ScraperBuildResult) -> int:
        hints = build_result.runner_hints

        if hints.max_pages_soft_limit <= 2:
            return 20

        base = hints.max_pages_soft_limit * 20
        base = max(100, base)

        return min(base, settings.runtime_budget_max_output_records)

    async def run(self, build_result: ScraperBuildResult) -> RunnerResult:
        config = build_result.config
        hints = build_result.runner_hints

        stats = RunnerExecutionStats()
        warnings: list[str] = []
        errors: list[str] = []
        raw_records: list[RawRecord] = []
        visited_urls: list[str] = []
        debug_html_samples: list[str] = []

        if config.runtime_mode not in ("browser", "hybrid"):
            return RunnerResult(
                status="error",
                config=config,
                hints=hints,
                raw_records=[],
                stats=stats,
                warnings=["BrowserRunner only supports runtime_mode=browser|hybrid in this version."],
                errors=[],
                visited_urls=[],
            )

        if not config.start_urls:
            return RunnerResult(
                status="error",
                config=config,
                hints=hints,
                raw_records=[],
                stats=stats,
                warnings=["No start URLs provided for browser mode."],
                errors=[],
                visited_urls=[],
            )

        desired_fields = config.desired_fields or [field.field_name for field in config.field_plans]

        seen_pages: set[str] = set()
        queue: list[str] = list(config.start_urls)
        seen_detail_urls: set[str] = set()

        max_listing_pages = min(
            max(1, hints.max_pages_soft_limit),
            settings.runtime_budget_max_listing_pages,
        )
        max_detail_pages = self._compute_max_detail_pages(build_result)
        max_output_records = self._compute_max_output_records(build_result)

        listing_pages_fetched = 0
        detail_pages_fetched = 0
        consecutive_empty_pages = 0
        max_consecutive_empty_pages = 3

        proxy_config = _choose_browser_proxy()

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-blink-features=AutomationControlled",
                    "--disable-infobars",
                    "--disable-dev-shm-usage",
                ],
            )
            context = await browser.new_context(
                proxy=proxy_config,
                viewport={"width": 1920, "height": 1080},
                locale="en-US",
                timezone_id="America/New_York",
            )
            page = await context.new_page()

            if _STEALTH_AVAILABLE and _STEALTH_INSTANCE is not None:
                await _STEALTH_INSTANCE.apply_stealth_async(page)

            try:
                while queue and listing_pages_fetched < max_listing_pages:
                    if stats.records_extracted >= max_output_records:
                        warnings.append(
                            f"Stopped browser extraction after reaching max_output_records={max_output_records}."
                        )
                        break

                    current_url = queue.pop(0)
                    if current_url in seen_pages:
                        continue
                    seen_pages.add(current_url)

                    try:
                        final_url, html = await self._render_page(page, current_url)
                    except Exception as exc:
                        errors.append(
                            f"Failed to render listing page {current_url}: "
                            f"{type(exc).__name__}: {repr(exc)}"
                        )
                        stats.errors_count += 1
                        continue

                    visited_urls.append(final_url)
                    listing_pages_fetched += 1
                    stats.pages_fetched += 1
                    stats.listing_pages_processed += 1

                    extracted = extract_listing_records(
                        page_url=final_url,
                        html=html,
                        desired_fields=desired_fields,
                        selector_plan=config.listing_selector_plan,
                    )

                    if not extracted:
                        warnings.append(f"No listing records extracted from rendered page {final_url}")
                        consecutive_empty_pages += 1
                        if not debug_html_samples:
                            snippet = (html or "")[:2000]
                            if snippet:
                                debug_html_samples.append(
                                    f"reason=browser_empty_extraction\nurl={final_url}\n\n{snippet}"
                                )
                    else:
                        consecutive_empty_pages = 0

                    for record in extracted:
                        if stats.records_extracted >= max_output_records:
                            break

                        self._apply_record_diagnostics(stats, record)

                        detail_url = record.get("_detail_url")
                        source_url = record.get("_source_url") or final_url

                        should_visit_detail = (
                            config.traversal_mode == "listing_then_detail"
                            and detail_url
                            and detail_url not in seen_detail_urls
                        )

                        if should_visit_detail:
                            if detail_pages_fetched >= max_detail_pages:
                                warnings.append(
                                    f"Stopped browser detail traversal after reaching max_detail_pages={max_detail_pages}."
                                )
                            else:
                                seen_detail_urls.add(detail_url)
                                detail_pages_fetched += 1

                                try:
                                    detail_final_url, detail_html = await self._render_page(page, detail_url)
                                    visited_urls.append(detail_final_url)
                                    stats.pages_fetched += 1
                                    stats.detail_pages_processed += 1
                                    stats.detail_fetch_success_count += 1

                                    enriched_record = enrich_record_from_detail_html(
                                        record=record,
                                        html=detail_html,
                                        desired_fields=desired_fields,
                                        selector_plan=config.detail_selector_plan,
                                    )
                                except Exception as exc:
                                    enriched_record = record
                                    warnings.append(
                                        f"Failed to render detail page {detail_url}: "
                                        f"{type(exc).__name__}: {repr(exc)}"
                                    )
                                    stats.errors_count += 1
                                    stats.detail_fetch_fail_count += 1

                                cleaned = {
                                    key: value
                                    for key, value in enriched_record.items()
                                    if not key.startswith("_")
                                }

                                raw_records.append(
                                    RawRecord(
                                        data=cleaned,
                                        source_url=source_url,
                                        detail_url=detail_url,
                                    )
                                )
                                stats.records_extracted += 1

                                if stats.records_extracted >= max_output_records:
                                    warnings.append(
                                        f"Stopped browser extraction after reaching max_output_records={max_output_records}."
                                    )
                                    break
                        else:
                            cleaned = {
                                key: value
                                for key, value in record.items()
                                if not key.startswith("_")
                            }

                            raw_records.append(
                                RawRecord(
                                    data=cleaned,
                                    source_url=source_url,
                                    detail_url=detail_url,
                                )
                            )
                            stats.records_extracted += 1

                            if stats.records_extracted >= max_output_records:
                                warnings.append(
                                    f"Stopped browser extraction after reaching max_output_records={max_output_records}."
                                )
                                break

                    if stats.records_extracted >= max_output_records:
                        break

                    if consecutive_empty_pages >= max_consecutive_empty_pages:
                        warnings.append(
                            f"Stopped browser listing traversal after {consecutive_empty_pages} consecutive empty pages."
                        )
                        break

                    next_url = find_next_page_url(
                        current_url=final_url,
                        html=html,
                        pagination_mode=config.pagination_mode,
                        selector_plan=config.pagination_selector_plan,
                    )
                    if next_url and next_url not in seen_pages and next_url not in queue:
                        queue.append(next_url)
                        stats.pagination_next_count += 1

            finally:
                await page.close()
                await context.close()
                await browser.close()

        if listing_pages_fetched >= max_listing_pages and queue:
            warnings.append(
                f"Stopped browser listing traversal after reaching max_listing_pages={max_listing_pages}."
            )

        status = "ok"
        if errors and raw_records:
            status = "partial"
        elif errors and not raw_records:
            status = "error"

        domain = config.target_domains[0] if config.target_domains else (
            urlparse(config.start_urls[0]).netloc if config.start_urls else "unknown"
        )

        if raw_records:
            warnings.append(f"Browser mode extracted {len(raw_records)} record(s) from {domain}.")

        return RunnerResult(
            status=status,
            config=config,
            hints=hints,
            raw_records=raw_records,
            stats=stats,
            warnings=list(dict.fromkeys(warnings)),
            errors=list(dict.fromkeys(errors)),
            visited_urls=visited_urls,
            debug_html_samples=list(dict.fromkeys(debug_html_samples)),
        )