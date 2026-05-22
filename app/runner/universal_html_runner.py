from __future__ import annotations
from app.logging_utils import get_debug_sample_limit, log_debug_probe
import asyncio
import logging
from app.runner.http_client import RunnerHttpClient
from app.runner.pagination_fetcher import find_next_page_url
from app.runner.listing_extractor import extract_listing_records
from app.runner.detail_extractor import enrich_record_from_detail_html
from app.runner_contract import RawRecord, RunnerExecutionStats, RunnerResult
from app.schemas_builder import ScraperBuildResult
from app.config import settings


class UniversalHtmlRunner:
    """
    Deterministic HTML runner.

    Execution order:
    - selector-first extraction when selector plans are available
    - heuristic fallback extraction
    - pagination traversal
    - optional detail-page enrichment
    - diagnostics counters for actual extraction paths

    v2 improvements:
    - hard cap for detail traversal
    - hard cap for output records
    - safer stop conditions for full runs
    """

    def _build_debug_html_sample(self, *, url: str, html: str, reason: str) -> str | None:
        if not html:
            return None
        return f"reason={reason}\nurl={url}\n\n{html[:2000]}"
    
    def _log_record_probe(self, *, phase: str, idx: int, record: dict) -> None:
        description = record.get("description")
        if isinstance(description, str):
            description = description[:500]

        log_debug_probe(
            "runner_record_probe",
            phase=phase,
            idx=idx,
            title=record.get("title"),
            company_name=record.get("company_name"),
            location=record.get("location"),
            date_posted=record.get("date_posted"),
            apply_url=record.get("apply_url"),
            url=record.get("url"),
            detail_url=record.get("_detail_url"),
            source_url=record.get("_source_url"),
            diagnostic_source=record.get("_diagnostic_source"),
            description=description,
        )

    def _log_detail_enrichment_probe(
        self,
        *,
        detail_url: str,
        detail_final_url: str | None,
        before_record: dict,
        after_record: dict,
    ) -> None:
        before_description = before_record.get("description")
        after_description = after_record.get("description")

        if isinstance(before_description, str):
            before_description = before_description[:500]

        if isinstance(after_description, str):
            after_description = after_description[:500]

        log_debug_probe(
            "runner_detail_fetch",
            detail_url=detail_url,
            detail_final_url=detail_final_url,
        )
        log_debug_probe(
            "runner_detail_before",
            title=before_record.get("title"),
            company_name=before_record.get("company_name"),
            location=before_record.get("location"),
            date_posted=before_record.get("date_posted"),
            apply_url=before_record.get("apply_url"),
            url=before_record.get("url"),
            description=before_description,
        )
        log_debug_probe(
            "runner_detail_after",
            title=after_record.get("title"),
            company_name=after_record.get("company_name"),
            location=after_record.get("location"),
            date_posted=after_record.get("date_posted"),
            apply_url=after_record.get("apply_url"),
            url=after_record.get("url"),
            description=after_description,
        )

    async def _fetch_and_enrich_detail(
        self,
        client: RunnerHttpClient,
        semaphore: asyncio.Semaphore,
        record: dict,
        desired_fields: list[str],
        detail_url: str,
        detail_selector_plan,
    ) -> tuple[dict, str | None, str | None, str | None]:
        async with semaphore:
            try:
                detail_status, detail_final_url, detail_html = await client.fetch_text(
                    detail_url,
                    retries=2,
                    retry_delay_seconds=1.0,
                )

                if detail_status is not None and detail_status < 400:
                    enriched = enrich_record_from_detail_html(
                        record=record,
                        html=detail_html,
                        desired_fields=desired_fields,
                        selector_plan=detail_selector_plan,
                    )
                    self._log_detail_enrichment_probe(
                        detail_url=detail_url,
                        detail_final_url=detail_final_url,
                        before_record=record,
                        after_record=enriched,
                    )
                    return enriched, detail_final_url, None, None

                return (
                    record,
                    detail_final_url,
                    f"Detail page returned status {detail_status} for {detail_url}",
                    "status_error",
                )

            except Exception as exc:
                return (
                    record,
                    None,
                    f"Failed to fetch detail page {detail_url}: {type(exc).__name__}: {repr(exc)}",
                    type(exc).__name__,
                )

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

        # Trial mode: very small and cheap.
        if hints.max_pages_soft_limit <= 2:
            return 20 if needs_detail_heavily else 10

        # Normal mode:
        # раньше было max(100, limit * 20), что легко раздувало run до 1000 detail pages.
        # Теперь делаем мягче и с жёстким потолком.
        base = hints.max_pages_soft_limit * (8 if needs_detail_heavily else 4)
        base = max(40, base)

        # жёсткий потолок для beta / normal prod-like run
        return min(base, settings.runtime_budget_max_detail_pages)

    def _compute_max_output_records(self, build_result: ScraperBuildResult) -> int:
        hints = build_result.runner_hints

        # Trial mode
        if hints.max_pages_soft_limit <= 2:
            return 20

        # Normal mode
        base = hints.max_pages_soft_limit * 20
        base = max(100, base)

        # Жёсткий потолок, чтобы не раздувать full run.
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

        if config.runtime_mode not in ("http", "hybrid"):
            return RunnerResult(
                status="error",
                config=config,
                hints=hints,
                raw_records=[],
                stats=stats,
                warnings=["UniversalHtmlRunner only supports runtime_mode=http|hybrid in this version."],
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
                warnings=["No start URLs provided."],
                errors=[],
                visited_urls=[],
            )

        desired_fields = config.desired_fields or [field.field_name for field in config.field_plans]

        seen_pages: set[str] = set()
        queue: list[str] = list(config.start_urls)
        seen_detail_urls: set[str] = set()

        listing_pages_fetched = 0
        detail_pages_fetched = 0
        consecutive_empty_pages = 0
        max_consecutive_empty_pages = 3

        max_listing_pages = min(
            max(1, hints.max_pages_soft_limit),
            settings.runtime_budget_max_listing_pages,
        )
        max_detail_pages = self._compute_max_detail_pages(build_result)
        max_output_records = self._compute_max_output_records(build_result)

        detail_fetch_concurrency = 8
        detail_semaphore = asyncio.Semaphore(detail_fetch_concurrency)

        async with RunnerHttpClient(polite_delay_ms=hints.polite_delay_ms) as client:
            while queue and listing_pages_fetched < max_listing_pages:
                if stats.records_extracted >= max_output_records:
                    warnings.append(
                        f"Stopped extraction after reaching max_output_records={max_output_records}."
                    )
                    break

                current_url = queue.pop(0)
                if current_url in seen_pages:
                    continue
                seen_pages.add(current_url)

                try:
                    status_code, final_url, html = await client.fetch_text(current_url)
                except Exception as exc:
                    errors.append(
                        f"Failed to fetch listing page {current_url}: "
                        f"{type(exc).__name__}: {repr(exc)}"
                    )
                    stats.errors_count += 1
                    continue

                visited_urls.append(final_url)
                listing_pages_fetched += 1
                stats.pages_fetched += 1
                stats.listing_pages_processed += 1

                if status_code is None or status_code >= 400:
                    errors.append(f"Listing page returned status {status_code} for {current_url}")
                    stats.errors_count += 1
                    if not debug_html_samples:
                        sample = self._build_debug_html_sample(
                            url=final_url,
                            html=html,
                            reason=f"http_status_{status_code}",
                        )
                        if sample:
                            debug_html_samples.append(sample)
                    continue

                extracted = extract_listing_records(
                    page_url=final_url,
                    html=html,
                    desired_fields=desired_fields,
                    selector_plan=config.listing_selector_plan,
                )

                for idx, probe_record in enumerate(extracted[:get_debug_sample_limit()]):
                    self._log_record_probe(
                        phase="listing_extracted",
                        idx=idx,
                        record=probe_record,
                    )

                if not config.listing_selector_plan and extracted:
                    learned = None

                    try:
                        from app.selector_learning import learn_listing_selector_plan

                        learned = learn_listing_selector_plan(
                            html=html,
                            records=extracted,
                            desired_fields=desired_fields,
                        )
                    except Exception as exc:
                        warnings.append(f"Selector learning failed: {type(exc).__name__}: {repr(exc)}")

                    if learned:
                        config.listing_selector_plan = learned
                        warnings.append("Auto selector learning applied.")

                if not extracted:
                    warnings.append(f"No listing records extracted from {final_url}")
                    consecutive_empty_pages += 1
                    if not debug_html_samples:
                        sample = self._build_debug_html_sample(
                            url=final_url,
                            html=html,
                            reason="empty_extraction",
                        )
                        if sample:
                            debug_html_samples.append(sample)
                else:
                    consecutive_empty_pages = 0

                detail_tasks: list[asyncio.Task] = []
                detail_records_meta: list[tuple[dict, str | None, str]] = []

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

                    log_debug_probe(
                        "runner_detail_decision",
                        title=record.get("title"),
                        detail_url=detail_url,
                        should_visit_detail=should_visit_detail,
                        seen_before=bool(detail_url and detail_url in seen_detail_urls),
                    )

                    if should_visit_detail:
                        if detail_pages_fetched >= max_detail_pages:
                            warnings.append(
                                f"Stopped detail traversal after reaching max_detail_pages={max_detail_pages}."
                            )
                        else:
                            seen_detail_urls.add(detail_url)
                            detail_pages_fetched += 1

                            detail_tasks.append(
                                asyncio.create_task(
                                    self._fetch_and_enrich_detail(
                                        client=client,
                                        semaphore=detail_semaphore,
                                        record=record,
                                        desired_fields=desired_fields,
                                        detail_url=detail_url,
                                        detail_selector_plan=config.detail_selector_plan,
                                    )
                                )
                            )
                            detail_records_meta.append((record, detail_url, source_url))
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
                                f"Stopped extraction after reaching max_output_records={max_output_records}."
                            )
                            break

                if detail_tasks:
                    detail_results = await asyncio.gather(*detail_tasks, return_exceptions=False)

                    for (_, detail_url, source_url), result in zip(detail_records_meta, detail_results):
                        if stats.records_extracted >= max_output_records:
                            break

                        enriched_record, detail_final_url, warning_message, exception_kind = result

                        if detail_final_url:
                            visited_urls.append(detail_final_url)
                            stats.pages_fetched += 1
                            stats.detail_pages_processed += 1

                        if warning_message:
                            warnings.append(warning_message)

                        if exception_kind:
                            stats.errors_count += 1
                            stats.detail_fetch_fail_count += 1
                        else:
                            stats.detail_fetch_success_count += 1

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
                        f"Stopped extraction after reaching max_output_records={max_output_records}."
                    )
                    break

                if (
                    config.traversal_mode == "listing_then_detail"
                    and max_detail_pages > 0
                    and detail_pages_fetched >= max_detail_pages
                ):
                    warnings.append(
                        f"Stopped listing traversal early: detail budget exhausted "
                        f"(detail_pages_fetched={detail_pages_fetched}, "
                        f"max_detail_pages={max_detail_pages})."
                    )
                    break

                if consecutive_empty_pages >= max_consecutive_empty_pages:
                    warnings.append(
                        f"Stopped listing traversal after {consecutive_empty_pages} consecutive empty pages."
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

        if listing_pages_fetched >= max_listing_pages and queue:
            warnings.append(
                f"Stopped listing traversal after reaching max_listing_pages={max_listing_pages}."
            )

        status = "ok"
        if errors and raw_records:
            status = "partial"
        elif errors and not raw_records:
            status = "error"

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