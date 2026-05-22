from __future__ import annotations

import json
from typing import Any

from app.db import get_connection
from app.schemas_builder import (
    DetailSelectorPlan,
    FieldSelectorPlan,
    ListingSelectorPlan,
    ScraperConfig,
    SelectorCandidate,
)
from app.schemas_explorer import SiteTargetExploration


SELECTOR_MEMORY_NOTE_PREFIX = "Selector memory hit:"


def init_selector_memory_table() -> None:
    conn = get_connection()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS domain_selector_memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                domain TEXT NOT NULL,
                site_type TEXT NOT NULL,
                selector_scope TEXT NOT NULL,
                field_name TEXT NOT NULL,
                selectors_json TEXT NOT NULL,
                success_count INTEGER NOT NULL DEFAULT 1,
                last_success_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(domain, site_type, selector_scope, field_name)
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


def _infer_listing_field_selectors(
    *,
    domain: str,
    site_type: str,
    desired_fields: list[str],
) -> dict[str, list[SelectorCandidate]]:
    lowered_domain = domain.lower()
    lowered_site_type = site_type.lower()

    field_map: dict[str, list[SelectorCandidate]] = {}

    for field in desired_fields:
        key = field.lower()
        selectors: list[SelectorCandidate] = []

        if "quotes.toscrape.com" in lowered_domain:
            if key in {"title", "name"}:
                selectors = [
                    SelectorCandidate(
                        kind="css",
                        value="span.text",
                        target="text",
                        confidence=0.95,
                        notes="quote text",
                    ),
                ]
            elif key in {"description", "content", "body", "text", "details"}:
                selectors = [
                    SelectorCandidate(
                        kind="css",
                        value="small.author",
                        target="text",
                        confidence=0.90,
                        notes="quote author",
                    ),
                ]
            elif key in {"url", "link", "source_url", "website"}:
                selectors = [
                    SelectorCandidate(
                        kind="css",
                        value="span a[href]",
                        attr="href",
                        target="attr",
                        confidence=0.70,
                        notes="quote detail link",
                    ),
                ]

        elif "books.toscrape.com" in lowered_domain:
            if key in {"title", "name"}:
                selectors = [
                    SelectorCandidate(
                        kind="css",
                        value="h3 a",
                        attr="title",
                        target="attr",
                        confidence=0.95,
                        notes="book title",
                    ),
                ]
            elif key in {"price", "amount", "cost"}:
                selectors = [
                    SelectorCandidate(
                        kind="css",
                        value=".price_color",
                        target="text",
                        confidence=0.95,
                        notes="book price",
                    ),
                ]
            elif key in {"url", "link", "source_url", "website"}:
                selectors = [
                    SelectorCandidate(
                        kind="css",
                        value="h3 a",
                        attr="href",
                        target="attr",
                        confidence=0.90,
                        notes="book detail link",
                    ),
                ]

        elif lowered_site_type == "product_catalog":
            if key in {"title", "name", "product_name"}:
                selectors = [
                    SelectorCandidate(kind="css", value="h2 a", target="text", confidence=0.60),
                    SelectorCandidate(kind="css", value="h3 a", target="text", confidence=0.60),
                    SelectorCandidate(kind="css", value=".title", target="text", confidence=0.55),
                ]
            elif key in {"price", "amount", "cost"}:
                selectors = [
                    SelectorCandidate(kind="css", value=".price", target="text", confidence=0.60),
                    SelectorCandidate(kind="css", value=".price_color", target="text", confidence=0.60),
                    SelectorCandidate(kind="css", value="[class*=price]", target="text", confidence=0.55),
                ]
            elif key in {"url", "link", "source_url", "website"}:
                selectors = [
                    SelectorCandidate(kind="css", value="a[href]", attr="href", target="attr", confidence=0.55),
                ]

        elif lowered_site_type in {"directory", "company_database", "mixed_listing_site"}:
            if key in {"title", "name", "company_name"}:
                selectors = [
                    SelectorCandidate(kind="css", value="h2 a", target="text", confidence=0.55),
                    SelectorCandidate(kind="css", value="h3 a", target="text", confidence=0.55),
                    SelectorCandidate(kind="css", value=".title", target="text", confidence=0.55),
                    SelectorCandidate(kind="css", value=".name", target="text", confidence=0.55),
                ]
            elif key in {"description", "content", "body", "text", "details"}:
                selectors = [
                    SelectorCandidate(kind="css", value=".description", target="text", confidence=0.55),
                    SelectorCandidate(kind="css", value=".summary", target="text", confidence=0.55),
                    SelectorCandidate(kind="css", value="p", target="text", confidence=0.45),
                ]
            elif key in {"url", "link", "source_url", "website"}:
                selectors = [
                    SelectorCandidate(kind="css", value="a[href]", attr="href", target="attr", confidence=0.55),
                ]

        if selectors:
            field_map[field] = selectors

    return field_map


def _infer_detail_field_selectors(
    *,
    domain: str,
    site_type: str,
    desired_fields: list[str],
) -> dict[str, list[SelectorCandidate]]:
    lowered_domain = domain.lower()
    lowered_site_type = site_type.lower()

    field_map: dict[str, list[SelectorCandidate]] = {}

    for field in desired_fields:
        key = field.lower()
        selectors: list[SelectorCandidate] = []

        if "books.toscrape.com" in lowered_domain:
            if key in {"description", "content", "body", "text", "details", "full_description"}:
                selectors = [
                    SelectorCandidate(
                        kind="css",
                        value="#product_description ~ p",
                        target="text",
                        confidence=0.98,
                        notes="book product description",
                    ),
                    SelectorCandidate(
                        kind="css",
                        value="[itemprop=description]",
                        target="text",
                        confidence=0.80,
                        notes="semantic description fallback",
                    ),
                ]
            elif key in {"title", "name"}:
                selectors = [
                    SelectorCandidate(
                        kind="css",
                        value=".product_main h1",
                        target="text",
                        confidence=0.90,
                        notes="book detail title",
                    ),
                ]
            elif key in {"price", "amount", "cost"}:
                selectors = [
                    SelectorCandidate(
                        kind="css",
                        value=".price_color",
                        target="text",
                        confidence=0.90,
                        notes="book detail price",
                    ),
                ]

        elif "quotes.toscrape.com" in lowered_domain:
            if key in {"description", "content", "body", "text", "details"}:
                selectors = [
                    SelectorCandidate(
                        kind="css",
                        value="small.author",
                        target="text",
                        confidence=0.90,
                        notes="quote author",
                    ),
                ]
            elif key in {"title", "name"}:
                selectors = [
                    SelectorCandidate(
                        kind="css",
                        value="span.text",
                        target="text",
                        confidence=0.95,
                        notes="quote text",
                    ),
                ]

        elif lowered_site_type == "product_catalog":
            if key in {"description", "content", "body", "text", "details", "full_description"}:
                selectors = [
                    SelectorCandidate(kind="css", value="[itemprop=description]", target="text", confidence=0.70),
                    SelectorCandidate(kind="css", value=".description", target="text", confidence=0.65),
                    SelectorCandidate(kind="css", value=".product-description", target="text", confidence=0.65),
                    SelectorCandidate(kind="css", value="main p", target="text", confidence=0.45),
                ]
            elif key in {"title", "name", "product_name"}:
                selectors = [
                    SelectorCandidate(kind="css", value="h1", target="text", confidence=0.70),
                    SelectorCandidate(kind="css", value=".product-title", target="text", confidence=0.65),
                ]
            elif key in {"price", "amount", "cost"}:
                selectors = [
                    SelectorCandidate(kind="css", value=".price", target="text", confidence=0.70),
                    SelectorCandidate(kind="css", value=".price_color", target="text", confidence=0.70),
                    SelectorCandidate(kind="css", value="[class*=price]", target="text", confidence=0.60),
                ]
            elif key in {"email", "contact_email"}:
                selectors = [
                    SelectorCandidate(kind="css", value="a[href^='mailto:']", attr="href", target="attr", confidence=0.70),
                ]
            elif key in {"phone", "contact_phone", "mobile"}:
                selectors = [
                    SelectorCandidate(kind="css", value="a[href^='tel:']", attr="href", target="attr", confidence=0.70),
                ]

        elif lowered_site_type in {"directory", "company_database", "mixed_listing_site"}:
            if key in {"description", "content", "body", "text", "details", "full_description"}:
                selectors = [
                    SelectorCandidate(kind="css", value=".description", target="text", confidence=0.65),
                    SelectorCandidate(kind="css", value=".company-description", target="text", confidence=0.65),
                    SelectorCandidate(kind="css", value=".job-description", target="text", confidence=0.65),
                    SelectorCandidate(kind="css", value="article p", target="text", confidence=0.45),
                    SelectorCandidate(kind="css", value="main p", target="text", confidence=0.45),
                ]
            elif key in {"email", "contact_email"}:
                selectors = [
                    SelectorCandidate(kind="css", value="a[href^='mailto:']", attr="href", target="attr", confidence=0.75),
                ]
            elif key in {"phone", "contact_phone", "mobile"}:
                selectors = [
                    SelectorCandidate(kind="css", value="a[href^='tel:']", attr="href", target="attr", confidence=0.75),
                ]
            elif key in {"location", "city", "address"}:
                selectors = [
                    SelectorCandidate(kind="css", value=".location", target="text", confidence=0.60),
                    SelectorCandidate(kind="css", value=".city", target="text", confidence=0.60),
                    SelectorCandidate(kind="css", value=".address", target="text", confidence=0.60),
                ]

        if selectors:
            field_map[field] = selectors

    return field_map


def fetch_selector_memory(domain: str, site_type: str | None = None) -> list[dict[str, Any]]:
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
                    selector_scope,
                    field_name,
                    selectors_json,
                    success_count,
                    last_success_at,
                    created_at
                FROM domain_selector_memory
                WHERE domain = ? AND site_type = ?
                ORDER BY success_count DESC, last_success_at DESC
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
                    selector_scope,
                    field_name,
                    selectors_json,
                    success_count,
                    last_success_at,
                    created_at
                FROM domain_selector_memory
                WHERE domain = ?
                ORDER BY success_count DESC, last_success_at DESC
                """,
                (normalized_domain,),
            ).fetchall()

        return [
            {
                "id": int(row["id"]),
                "domain": row["domain"],
                "site_type": row["site_type"],
                "selector_scope": row["selector_scope"],
                "field_name": row["field_name"],
                "selectors": json.loads(row["selectors_json"]),
                "success_count": int(row["success_count"]),
                "last_success_at": row["last_success_at"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]
    finally:
        conn.close()


def upsert_selector_memory(
    *,
    domain: str,
    site_type: str,
    selector_scope: str,
    field_name: str,
    selectors: list[SelectorCandidate],
) -> None:
    normalized_domain = _normalize_domain(domain)
    if not normalized_domain or not field_name or not selectors:
        return

    selectors_payload = json.dumps(
        [item.model_dump(mode="json") for item in selectors],
        ensure_ascii=False,
    )

    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO domain_selector_memory (
                domain,
                site_type,
                selector_scope,
                field_name,
                selectors_json,
                success_count,
                last_success_at
            )
            VALUES (?, ?, ?, ?, ?, 1, CURRENT_TIMESTAMP)
            ON CONFLICT(domain, site_type, selector_scope, field_name)
            DO UPDATE SET
                selectors_json = excluded.selectors_json,
                success_count = domain_selector_memory.success_count + 1,
                last_success_at = CURRENT_TIMESTAMP
            """,
            (
                normalized_domain,
                site_type or "unknown",
                selector_scope,
                field_name,
                selectors_payload,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def remember_successful_selectors(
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

        listing_field_map = _infer_listing_field_selectors(
            domain=domain,
            site_type=target.site_type,
            desired_fields=config.desired_fields,
        )

        for field_name, selectors in listing_field_map.items():
            upsert_selector_memory(
                domain=domain,
                site_type=target.site_type,
                selector_scope="listing",
                field_name=field_name,
                selectors=selectors,
            )

        detail_field_map = _infer_detail_field_selectors(
            domain=domain,
            site_type=target.site_type,
            desired_fields=config.desired_fields,
        )

        for field_name, selectors in detail_field_map.items():
            upsert_selector_memory(
                domain=domain,
                site_type=target.site_type,
                selector_scope="detail",
                field_name=field_name,
                selectors=selectors,
            )


def apply_selector_memory_to_config(
    *,
    config: ScraperConfig,
    targets_analysis: list[SiteTargetExploration],
) -> ScraperConfig:
    for target in targets_analysis:
        domain = _normalize_domain(target.domain)
        if not domain:
            continue

        memories = fetch_selector_memory(domain=domain, site_type=target.site_type)
        if not memories:
            continue

        if config.listing_selector_plan is None:
            config.listing_selector_plan = ListingSelectorPlan()

        if config.detail_selector_plan is None:
            config.detail_selector_plan = DetailSelectorPlan()

        listing_field_selector_plans = list(config.listing_selector_plan.field_selector_plans or [])
        detail_field_selector_plans = list(config.detail_selector_plan.field_selector_plans or [])

        existing_listing_fields = {item.field_name for item in listing_field_selector_plans}
        existing_detail_fields = {item.field_name for item in detail_field_selector_plans}

        for memory in memories:
            field_name = memory.get("field_name")
            selector_scope = memory.get("selector_scope")
            if not field_name or not selector_scope:
                continue

            raw_selectors = memory.get("selectors") or []
            selectors: list[SelectorCandidate] = []

            for item in raw_selectors:
                try:
                    selectors.append(SelectorCandidate.model_validate(item))
                except Exception:
                    continue

            if not selectors:
                continue

            if selector_scope == "listing":
                if field_name in existing_listing_fields:
                    continue
                listing_field_selector_plans.append(
                    FieldSelectorPlan(
                        field_name=field_name,
                        source_type="listing_page",
                        selectors=selectors,
                        fallback_to_heuristics=True,
                    )
                )
                existing_listing_fields.add(field_name)

            elif selector_scope == "detail":
                if field_name in existing_detail_fields:
                    continue
                detail_field_selector_plans.append(
                    FieldSelectorPlan(
                        field_name=field_name,
                        source_type="detail_page",
                        selectors=selectors,
                        fallback_to_heuristics=True,
                    )
                )
                existing_detail_fields.add(field_name)

        config.listing_selector_plan.field_selector_plans = listing_field_selector_plans
        config.detail_selector_plan.field_selector_plans = detail_field_selector_plans

        listing_hits = sum(1 for memory in memories if memory.get("selector_scope") == "listing")
        detail_hits = sum(1 for memory in memories if memory.get("selector_scope") == "detail")
        total_hits = listing_hits + detail_hits

        if total_hits > 0:
            config.notes.append(
                f"{SELECTOR_MEMORY_NOTE_PREFIX} domain={domain}, site_type={target.site_type}, "
                f"selector_count={total_hits}, listing={listing_hits}, detail={detail_hits}."
            )

    config.notes = _dedupe_strings(config.notes, limit=180)
    return config


def count_selector_memory_hits(config: ScraperConfig) -> int:
    return sum(
        1 for item in config.notes
        if str(item).startswith(SELECTOR_MEMORY_NOTE_PREFIX)
    )