from __future__ import annotations

import json
from typing import Any

from app.db import get_connection
from app.schemas_builder import ApiExtractionPlan, ScraperConfig
from app.schemas_explorer import SiteTargetExploration


MEMORY_NOTE_PREFIX = "Knowledge memory hit:"


def _normalize_domain(value: str | None) -> str:
    return (value or "").strip().lower()


def _filter_urls_for_domain(values: list[str], domain: str) -> list[str]:
    domain = _normalize_domain(domain)
    result: list[str] = []

    for item in values or []:
        lowered = str(item).lower()
        if domain and domain in lowered:
            if item not in result:
                result.append(item)

    return result


def init_knowledge_memory_table() -> None:
    conn = get_connection()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS domain_config_memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain TEXT NOT NULL,
                site_type TEXT NOT NULL,
                runtime_mode TEXT NOT NULL,
                traversal_mode TEXT NOT NULL,
                pagination_mode TEXT NOT NULL,
                config_json TEXT NOT NULL,
                notes_json TEXT NOT NULL,
                success_count INTEGER NOT NULL DEFAULT 1,
                last_success_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(domain, site_type)
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def fetch_successful_domain_memory(domain: str, site_type: str | None = None) -> dict[str, Any] | None:
    normalized_domain = _normalize_domain(domain)
    if not normalized_domain:
        return None

    conn = get_connection()
    try:
        row = None

        if site_type:
            row = conn.execute(
                """
                SELECT
                    id,
                    domain,
                    site_type,
                    runtime_mode,
                    traversal_mode,
                    pagination_mode,
                    config_json,
                    notes_json,
                    success_count,
                    last_success_at,
                    created_at
                FROM domain_config_memory
                WHERE domain = ? AND site_type = ?
                ORDER BY success_count DESC, last_success_at DESC
                LIMIT 1
                """,
                (normalized_domain, site_type),
            ).fetchone()

        if row is None:
            row = conn.execute(
                """
                SELECT
                    id,
                    domain,
                    site_type,
                    runtime_mode,
                    traversal_mode,
                    pagination_mode,
                    config_json,
                    notes_json,
                    success_count,
                    last_success_at,
                    created_at
                FROM domain_config_memory
                WHERE domain = ?
                ORDER BY success_count DESC, last_success_at DESC
                LIMIT 1
                """,
                (normalized_domain,),
            ).fetchone()

        if row is None:
            return None

        return {
            "id": int(row["id"]),
            "domain": row["domain"],
            "site_type": row["site_type"],
            "runtime_mode": row["runtime_mode"],
            "traversal_mode": row["traversal_mode"],
            "pagination_mode": row["pagination_mode"],
            "config": json.loads(row["config_json"]),
            "notes": json.loads(row["notes_json"]),
            "success_count": int(row["success_count"]),
            "last_success_at": row["last_success_at"],
            "created_at": row["created_at"],
        }
    finally:
        conn.close()


def upsert_successful_domain_config(
    *,
    domain: str,
    site_type: str,
    config: ScraperConfig,
    notes: list[str] | None = None,
) -> None:
    normalized_domain = _normalize_domain(domain)
    if not normalized_domain:
        return

    notes = list(dict.fromkeys(notes or []))
    config_json = json.dumps(config.model_dump(mode="json"), ensure_ascii=False)
    notes_json = json.dumps(notes, ensure_ascii=False)

    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO domain_config_memory (
                domain,
                site_type,
                runtime_mode,
                traversal_mode,
                pagination_mode,
                config_json,
                notes_json,
                success_count,
                last_success_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, CURRENT_TIMESTAMP)
            ON CONFLICT(domain, site_type)
            DO UPDATE SET
                runtime_mode = excluded.runtime_mode,
                traversal_mode = excluded.traversal_mode,
                pagination_mode = excluded.pagination_mode,
                config_json = excluded.config_json,
                notes_json = excluded.notes_json,
                success_count = domain_config_memory.success_count + 1,
                last_success_at = CURRENT_TIMESTAMP
            """,
            (
                normalized_domain,
                site_type or "unknown",
                config.runtime_mode,
                config.traversal_mode,
                config.pagination_mode,
                config_json,
                notes_json,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def remember_successful_domain_configs(
    *,
    config: ScraperConfig,
    targets_analysis: list[SiteTargetExploration],
    runner_status: str,
    cleaner_status: str,
    output_records: int,
) -> None:
    if runner_status != "ok":
        return

    if cleaner_status not in {"ok", "partial"}:
        return

    if output_records <= 0:
        return

    seen_domains: set[str] = set()

    for target in targets_analysis:
        domain = _normalize_domain(target.domain)
        if not domain or domain in seen_domains:
            continue
        seen_domains.add(domain)

        memory_notes = [
            f"Stored after successful run for domain={domain}.",
            f"site_type={target.site_type}",
            f"mode={target.recommended_extraction_mode}",
        ]

        for item in config.notes[:8]:
            if item not in memory_notes:
                memory_notes.append(item)

        upsert_successful_domain_config(
            domain=domain,
            site_type=target.site_type,
            config=config,
            notes=memory_notes,
        )


def apply_domain_memory_to_config(
    *,
    config: ScraperConfig,
    targets_analysis: list[SiteTargetExploration],
) -> ScraperConfig:
    for target in targets_analysis:
        domain = _normalize_domain(target.domain)
        if not domain:
            continue

        memory = fetch_successful_domain_memory(domain=domain, site_type=target.site_type)
        if not memory:
            continue

        memory_config = memory.get("config") or {}
        remembered_runtime = str(memory.get("runtime_mode") or "").strip()
        remembered_traversal = str(memory.get("traversal_mode") or "").strip()
        remembered_pagination = str(memory.get("pagination_mode") or "").strip()

        config.notes.append(
            f"{MEMORY_NOTE_PREFIX} domain={domain}, site_type={memory.get('site_type')}, "
            f"success_count={memory.get('success_count')}, last_success_at={memory.get('last_success_at')}."
        )

        # Safe mode reuse only when current signals support it.
        if config.runtime_mode == "http":
            if remembered_runtime == "api" and target.signal_summary.has_api_hint:
                config.runtime_mode = "api"
                config.notes.append(f"Memory reused runtime_mode=api for {domain}.")
            elif remembered_runtime == "browser" and target.signal_summary.is_probably_js_heavy:
                config.runtime_mode = "browser"
                config.notes.append(f"Memory reused runtime_mode=browser for {domain}.")
            elif remembered_runtime == "hybrid" and (
                target.signal_summary.has_api_hint or target.signal_summary.is_probably_js_heavy
            ):
                config.runtime_mode = "hybrid"
                config.notes.append(f"Memory reused runtime_mode=hybrid for {domain}.")

        if config.traversal_mode == "manual_review" and remembered_traversal and remembered_traversal != "manual_review":
            config.traversal_mode = remembered_traversal
            config.notes.append(f"Memory reused traversal_mode={remembered_traversal} for {domain}.")

        if config.pagination_mode in {"unknown", "none"} and remembered_pagination not in {"", "unknown", "none"}:
            config.pagination_mode = remembered_pagination
            config.notes.append(f"Memory reused pagination_mode={remembered_pagination} for {domain}.")

        remembered_listing = _filter_urls_for_domain(memory_config.get("listing_page_candidates", []), domain)
        remembered_detail = _filter_urls_for_domain(memory_config.get("detail_page_candidates", []), domain)
        remembered_api = _filter_urls_for_domain(memory_config.get("api_candidates", []), domain)

        # Do not restore raw remembered API candidates.
        # They are advisory and can become stale/noisy across runs.
        # Let the current run rebuild API candidates from fresh discovery instead.
        if remembered_api:
            config.notes.append(
                f"Memory skipped restoring {len(remembered_api[:10])} stale API candidate(s) for {domain}; "
                "current run will rely on fresh API discovery."
            )

        if not config.detail_page_candidates and remembered_detail:
            config.detail_page_candidates.extend(remembered_detail[:10])
            config.notes.append(f"Memory restored {len(remembered_detail[:10])} detail candidate(s) for {domain}.")

        if not config.api_candidates and remembered_api:
            config.api_candidates.extend(remembered_api[:10])
            config.notes.append(f"Memory restored {len(remembered_api[:10])} API candidate(s) for {domain}.")

        remembered_embedded = memory_config.get("embedded_data_candidates", []) or []
        if not config.embedded_data_candidates and remembered_embedded:
            config.embedded_data_candidates.extend(list(dict.fromkeys(remembered_embedded))[:10])
            config.notes.append(f"Memory restored embedded data hints for {domain}.")

        remembered_api_plan = memory_config.get("api_extraction_plan")
        if config.api_extraction_plan is None and isinstance(remembered_api_plan, dict):
            try:
                config.api_extraction_plan = ApiExtractionPlan.model_validate(remembered_api_plan)
                config.notes.append(f"Memory restored api_extraction_plan for {domain}.")
            except Exception:
                pass

        for item in memory.get("notes", [])[:5]:
            if item not in config.notes:
                config.notes.append(item)

    config.notes = list(dict.fromkeys(config.notes))
    return config


def count_memory_hits(config: ScraperConfig) -> int:
    return sum(
        1 for item in config.notes
        if str(item).startswith(MEMORY_NOTE_PREFIX)
    )