from __future__ import annotations

import json
from typing import Any

from app.db import get_connection
from app.export_contract import CleaningResult
from app.runner_contract import RunnerResult
from app.schemas_builder import ScraperConfig
from app.schemas_explorer import SiteTargetExploration


FAILURE_NOTE_PREFIX = "Failure memory hit:"
RECOVERY_NOTE_PREFIX = "Self-healing recovery:"


def init_failure_memory_table() -> None:
    conn = get_connection()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS domain_failure_memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain TEXT NOT NULL,
                site_type TEXT NOT NULL,
                failure_kind TEXT NOT NULL,
                runtime_mode TEXT NOT NULL,
                traversal_mode TEXT NOT NULL,
                signals_json TEXT NOT NULL,
                sample_urls_json TEXT NOT NULL,
                notes_json TEXT NOT NULL,
                fail_count INTEGER NOT NULL DEFAULT 1,
                last_failure_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(domain, site_type, failure_kind)
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def _normalize_domain(value: str | None) -> str:
    return (value or "").strip().lower()


def _dedupe_strings(values: list[str] | None, limit: int | None = None) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()

    for item in values or []:
        text = str(item or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
        if limit is not None and len(result) >= limit:
            break

    return result


def fetch_recent_failure_memory(domain: str, site_type: str | None = None) -> list[dict[str, Any]]:
    normalized_domain = _normalize_domain(domain)
    if not normalized_domain:
        return []

    conn = get_connection()
    try:
        if site_type:
            rows = conn.execute(
                """
                SELECT
                    id,
                    domain,
                    site_type,
                    failure_kind,
                    runtime_mode,
                    traversal_mode,
                    signals_json,
                    sample_urls_json,
                    notes_json,
                    fail_count,
                    last_failure_at,
                    created_at
                FROM domain_failure_memory
                WHERE domain = ? AND site_type = ?
                ORDER BY fail_count DESC, last_failure_at DESC
                LIMIT 5
                """,
                (normalized_domain, site_type),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT
                    id,
                    domain,
                    site_type,
                    failure_kind,
                    runtime_mode,
                    traversal_mode,
                    signals_json,
                    sample_urls_json,
                    notes_json,
                    fail_count,
                    last_failure_at,
                    created_at
                FROM domain_failure_memory
                WHERE domain = ?
                ORDER BY fail_count DESC, last_failure_at DESC
                LIMIT 5
                """,
                (normalized_domain,),
            ).fetchall()

        return [
            {
                "id": int(row["id"]),
                "domain": row["domain"],
                "site_type": row["site_type"],
                "failure_kind": row["failure_kind"],
                "runtime_mode": row["runtime_mode"],
                "traversal_mode": row["traversal_mode"],
                "signals": json.loads(row["signals_json"]),
                "sample_urls": json.loads(row["sample_urls_json"]),
                "notes": json.loads(row["notes_json"]),
                "fail_count": int(row["fail_count"]),
                "last_failure_at": row["last_failure_at"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]
    finally:
        conn.close()


def upsert_failure_memory(
    *,
    domain: str,
    site_type: str,
    failure_kind: str,
    runtime_mode: str,
    traversal_mode: str,
    signals: list[str] | None = None,
    sample_urls: list[str] | None = None,
    notes: list[str] | None = None,
) -> None:
    normalized_domain = _normalize_domain(domain)
    if not normalized_domain or not failure_kind:
        return

    payload_signals = json.dumps(_dedupe_strings(signals, limit=25), ensure_ascii=False)
    payload_sample_urls = json.dumps(_dedupe_strings(sample_urls, limit=12), ensure_ascii=False)
    payload_notes = json.dumps(_dedupe_strings(notes, limit=20), ensure_ascii=False)

    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO domain_failure_memory (
                domain,
                site_type,
                failure_kind,
                runtime_mode,
                traversal_mode,
                signals_json,
                sample_urls_json,
                notes_json,
                fail_count,
                last_failure_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, CURRENT_TIMESTAMP)
            ON CONFLICT(domain, site_type, failure_kind)
            DO UPDATE SET
                runtime_mode = excluded.runtime_mode,
                traversal_mode = excluded.traversal_mode,
                signals_json = excluded.signals_json,
                sample_urls_json = excluded.sample_urls_json,
                notes_json = excluded.notes_json,
                fail_count = domain_failure_memory.fail_count + 1,
                last_failure_at = CURRENT_TIMESTAMP
            """,
            (
                normalized_domain,
                site_type or "unknown",
                failure_kind,
                runtime_mode,
                traversal_mode,
                payload_signals,
                payload_sample_urls,
                payload_notes,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def _classify_failure_kind(
    *,
    config: ScraperConfig,
    runner_result: RunnerResult,
    cleaning_result: CleaningResult,
) -> str:
    errors_blob = " ".join([*runner_result.errors, *cleaning_result.errors]).lower()
    warnings_blob = " ".join([*runner_result.warnings, *cleaning_result.warnings]).lower()
    blockers = set(config.blockers or [])

    if not config.start_urls:
        return "config_no_start_urls"

    if "login_required" in blockers:
        return "auth_blocked"

    if "anti_bot_detected" in blockers or any(code in errors_blob for code in ["403", "429", "captcha", "cloudflare"]):
        return "access_blocked"

    if config.runtime_mode == "api" and not config.api_extraction_plan:
        return "api_plan_missing"

    if config.runtime_mode == "api" and runner_result.stats.api_pages_processed > 0 and not runner_result.raw_records:
        return "api_empty_records"

    if config.runtime_mode in ("browser", "hybrid") and "failed to render" in errors_blob:
        return "browser_render_failure"

    if runner_result.stats.detail_fetch_fail_count > 0 and runner_result.stats.detail_fetch_success_count == 0:
        return "detail_fetch_failure"

    if runner_result.stats.listing_pages_processed > 0 and runner_result.stats.records_extracted == 0:
        return "empty_extraction"

    if cleaning_result.quality_report.output_records == 0:
        return "cleaner_zero_output"

    if runner_result.status == "partial" or cleaning_result.status == "partial":
        if runner_result.stats.errors_count > 0:
            return "partial_runtime_failure"
        if "zero output" in warnings_blob:
            return "partial_quality_failure"

    return "generic_failure"


def _collect_failure_signals(
    *,
    config: ScraperConfig,
    runner_result: RunnerResult,
    cleaning_result: CleaningResult,
) -> list[str]:
    signals: list[str] = []

    for blocker in config.blockers:
        signals.append(f"blocker:{blocker}")

    if runner_result.stats.listing_pages_processed == 0:
        signals.append("listing_pages:0")
    if runner_result.stats.records_extracted == 0:
        signals.append("records:0")
    if runner_result.stats.detail_fetch_fail_count > 0:
        signals.append(f"detail_fetch_fail:{runner_result.stats.detail_fetch_fail_count}")
    if runner_result.stats.errors_count > 0:
        signals.append(f"runner_errors:{runner_result.stats.errors_count}")
    if cleaning_result.quality_report.output_records == 0:
        signals.append("cleaned_records:0")
    if cleaning_result.quality_report.dropped_empty_records > 0:
        signals.append(f"dropped_empty:{cleaning_result.quality_report.dropped_empty_records}")
    if cleaning_result.quality_report.dropped_duplicate_records > 0:
        signals.append(f"dropped_duplicates:{cleaning_result.quality_report.dropped_duplicate_records}")

    signals.extend(f"error:{item}" for item in runner_result.errors[:8])
    signals.extend(f"warning:{item}" for item in runner_result.warnings[:8])
    signals.extend(f"cleaner_warning:{item}" for item in cleaning_result.warnings[:8])

    return _dedupe_strings(signals, limit=30)


def remember_failed_domain_run(
    *,
    config: ScraperConfig,
    targets_analysis: list[SiteTargetExploration],
    runner_result: RunnerResult,
    cleaning_result: CleaningResult,
) -> None:
    success_like = (
        runner_result.status == "ok"
        and cleaning_result.status in {"ok", "partial"}
        and cleaning_result.quality_report.output_records > 0
    )
    if success_like:
        return

    failure_kind = _classify_failure_kind(
        config=config,
        runner_result=runner_result,
        cleaning_result=cleaning_result,
    )
    signals = _collect_failure_signals(
        config=config,
        runner_result=runner_result,
        cleaning_result=cleaning_result,
    )
    sample_urls = _dedupe_strings(
        list(config.start_urls) + list(runner_result.visited_urls),
        limit=12,
    )

    seen_domains: set[str] = set()
    for target in targets_analysis:
        domain = _normalize_domain(target.domain)
        if not domain or domain in seen_domains:
            continue
        seen_domains.add(domain)

        notes = [
            f"Recorded after runner_status={runner_result.status}, cleaner_status={cleaning_result.status}.",
            f"failure_kind={failure_kind}",
            f"runtime={config.runtime_mode}",
            f"traversal={config.traversal_mode}",
        ]
        notes.extend(config.notes[:6])

        upsert_failure_memory(
            domain=domain,
            site_type=target.site_type,
            failure_kind=failure_kind,
            runtime_mode=config.runtime_mode,
            traversal_mode=config.traversal_mode,
            signals=signals,
            sample_urls=sample_urls,
            notes=notes,
        )


def apply_failure_memory_to_config(
    *,
    config: ScraperConfig,
    targets_analysis: list[SiteTargetExploration],
) -> ScraperConfig:
    for target in targets_analysis:
        domain = _normalize_domain(target.domain)
        if not domain:
            continue

        memories = fetch_recent_failure_memory(domain=domain, site_type=target.site_type)
        if not memories:
            continue

        primary = memories[0]
        failure_kind = str(primary.get("failure_kind") or "unknown").strip()
        fail_count = int(primary.get("fail_count") or 0)
        last_failure_at = str(primary.get("last_failure_at") or "").strip()

        config.notes.append(
            f"{FAILURE_NOTE_PREFIX} domain={domain}, site_type={primary.get('site_type')}, "
            f"failure_kind={failure_kind}, fail_count={fail_count}, last_failure_at={last_failure_at}."
        )

        sample_urls = primary.get("sample_urls") or []
        if sample_urls:
            config.notes.append(
                f"Prior failing samples for {domain}: {', '.join(sample_urls[:3])}."
            )

        if config.runtime_mode == "http":
            if target.signal_summary.is_probably_js_heavy and failure_kind in {"empty_extraction", "browser_render_failure", "partial_runtime_failure"}:
                config.runtime_mode = "hybrid"
                config.notes.append(
                    f"{RECOVERY_NOTE_PREFIX} upgraded runtime_mode=http->hybrid for {domain} after prior {failure_kind}."
                )
            elif failure_kind == "access_blocked":
                config.notes.append(
                    f"{RECOVERY_NOTE_PREFIX} keep polite mode high for {domain}; previous run hit access limits."
                )

        elif config.runtime_mode == "api" and failure_kind in {"api_empty_records", "api_plan_missing"}:
            config.runtime_mode = "hybrid"
            config.notes.append(
                f"{RECOVERY_NOTE_PREFIX} upgraded runtime_mode=api->hybrid for {domain} after prior {failure_kind}."
            )

        if config.traversal_mode == "listing_then_detail" and failure_kind == "detail_fetch_failure":
            config.notes.append(
                f"{RECOVERY_NOTE_PREFIX} previous detail traversal was unstable for {domain}; prefer strong listing extraction first."
            )

        for signal in (primary.get("signals") or [])[:6]:
            config.notes.append(f"Failure signal for {domain}: {signal}")

        for note in (primary.get("notes") or [])[:4]:
            if note not in config.notes:
                config.notes.append(note)

    config.notes = _dedupe_strings(config.notes, limit=120)
    return config


def count_failure_memory_hits(config: ScraperConfig) -> int:
    return sum(1 for item in config.notes if str(item).startswith(FAILURE_NOTE_PREFIX))


def get_failure_signals(
    *,
    config: ScraperConfig,
    runner_result: RunnerResult,
    cleaning_result: CleaningResult,
) -> list[str]:
    return _collect_failure_signals(
        config=config,
        runner_result=runner_result,
        cleaning_result=cleaning_result,
    )


def count_recovery_actions(config: ScraperConfig) -> int:
    return sum(1 for item in config.notes if str(item).startswith(RECOVERY_NOTE_PREFIX))


def extract_failure_memory_notes(config: ScraperConfig) -> list[str]:
    return [
        str(item) for item in config.notes
        if str(item).startswith(FAILURE_NOTE_PREFIX)
    ]


def extract_recovery_notes(config: ScraperConfig) -> list[str]:
    return [
        str(item) for item in config.notes
        if str(item).startswith(RECOVERY_NOTE_PREFIX)
    ]


def get_current_run_failure_kind(
    *,
    config: ScraperConfig,
    runner_result: RunnerResult,
    cleaning_result: CleaningResult,
) -> str | None:
    success_like = (
        runner_result.status == "ok"
        and cleaning_result.status in {"ok", "partial"}
        and cleaning_result.quality_report.output_records > 0
    )
    if success_like:
        return None

    return _classify_failure_kind(
        config=config,
        runner_result=runner_result,
        cleaning_result=cleaning_result,
    )


def build_self_healing_summary(
    *,
    config: ScraperConfig,
    runner_result: RunnerResult,
    cleaning_result: CleaningResult,
) -> dict[str, Any]:
    current_run_failure_kind = get_current_run_failure_kind(
        config=config,
        runner_result=runner_result,
        cleaning_result=cleaning_result,
    )

    return {
        "enabled": True,
        "failure_memory_hits": count_failure_memory_hits(config),
        "recovery_actions": count_recovery_actions(config),
        "failure_memory_notes": extract_failure_memory_notes(config),
        "recovery_notes": extract_recovery_notes(config),
        "current_run_failure_kind": current_run_failure_kind,
        "current_run_recorded": current_run_failure_kind is not None,
    }
