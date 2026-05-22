from __future__ import annotations

from urllib.parse import urlparse

from app.runner.embedded_json_utils import (
    build_embedded_json_diagnostics,
    extract_embedded_json_payloads,
    extract_embedded_json_records,
)
from app.runner.http_client import RunnerHttpClient
from app.runner_contract import RawRecord, RunnerExecutionStats, RunnerResult
from app.schemas_builder import ScraperBuildResult


class EmbeddedJsonRunner:
    """
    Explicit embedded JSON execution path.

    v1.1 additions:
    - payload count diagnostics
    - candidate array diagnostics
    - per-page extraction summary
    """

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
                warnings=["EmbeddedJsonRunner only supports runtime_mode=http|hybrid in this version."],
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
                warnings=["No start URLs provided for embedded JSON mode."],
                errors=[],
                visited_urls=[],
            )

        desired_fields = config.desired_fields or [field.field_name for field in config.field_plans]
        max_pages = max(1, min(hints.max_pages_soft_limit, len(config.start_urls)))

        async with RunnerHttpClient(polite_delay_ms=hints.polite_delay_ms) as client:
            for current_url in config.start_urls[:max_pages]:
                try:
                    status_code, final_url, html = await client.fetch_text(
                        current_url,
                        retries=2,
                        retry_delay_seconds=1.0,
                    )
                except Exception as exc:
                    errors.append(
                        f"Failed to fetch embedded-json page {current_url}: "
                        f"{type(exc).__name__}: {repr(exc)}"
                    )
                    stats.errors_count += 1
                    continue

                visited_urls.append(final_url)
                stats.pages_fetched += 1
                stats.listing_pages_processed += 1

                if status_code is None or status_code >= 400:
                    errors.append(f"Embedded-json page returned status {status_code} for {current_url}")
                    stats.errors_count += 1
                    if not debug_html_samples:
                        snippet = (html or "")[:2000]
                        if snippet:
                            debug_html_samples.append(
                                f"reason=embedded_json_http_{status_code}\nurl={final_url}\n\n{snippet}"
                            )
                    continue

                payloads = extract_embedded_json_payloads(html)
                warnings.append(
                    f"Embedded JSON diagnostics: found {len(payloads)} payload(s) on {final_url}."
                )

                if payloads:
                    for idx, (_, payload) in enumerate(payloads[:3], start=1):
                        for line in build_embedded_json_diagnostics(payload, desired_fields):
                            warnings.append(f"{line} [payload#{idx} @ {final_url}]")

                extracted = extract_embedded_json_records(
                    html=html,
                    desired_fields=desired_fields,
                    page_url=final_url,
                )

                if not extracted:
                    warnings.append(f"No embedded JSON records extracted from {final_url}")
                    if not debug_html_samples:
                        snippet = (html or "")[:2000]
                        if snippet:
                            debug_html_samples.append(
                                f"reason=embedded_json_empty\nurl={final_url}\n\n{snippet}"
                            )
                    continue

                warnings.append(
                    f"Embedded JSON diagnostics: mapped {len(extracted)} record(s) from {final_url}."
                )

                for record in extracted:
                    cleaned = {key: value for key, value in record.items() if not key.startswith("_")}
                    detail_url = record.get("_detail_url")
                    source_url = record.get("_source_url") or final_url

                    raw_records.append(
                        RawRecord(
                            data=cleaned,
                            source_url=source_url,
                            detail_url=detail_url,
                        )
                    )
                    stats.records_extracted += 1
                    stats.embedded_json_used_count += 1

        status = "ok"
        if errors and raw_records:
            status = "partial"
        elif errors and not raw_records:
            status = "error"

        if raw_records and config.target_domains:
            domain = config.target_domains[0]
        elif config.start_urls:
            domain = urlparse(config.start_urls[0]).netloc
        else:
            domain = "unknown"

        if raw_records:
            warnings.append(f"Embedded JSON mode extracted {len(raw_records)} record(s) from {domain}.")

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