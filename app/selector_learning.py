from __future__ import annotations

import json
import re
from typing import Any

from bs4 import BeautifulSoup, Tag

from app.db import get_connection
from app.export_contract import CleaningResult
from app.runner_contract import RunnerResult
from app.schemas_builder import (
    DetailSelectorPlan,
    FieldSelectorPlan,
    ListingSelectorPlan,
    ScraperConfig,
    SelectorCandidate,
)
from app.schemas_explorer import SiteTargetExploration


SELECTOR_LEARNING_NOTE_PREFIX = "Selector learning hit:"


def init_selector_learning_table() -> None:
    conn = get_connection()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS domain_selector_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                domain TEXT NOT NULL,
                site_type TEXT NOT NULL,
                selector_scope TEXT NOT NULL,
                field_name TEXT NOT NULL,
                candidate_key TEXT NOT NULL,
                candidate_json TEXT NOT NULL,
                success_count INTEGER NOT NULL DEFAULT 0,
                fail_count INTEGER NOT NULL DEFAULT 0,
                last_outcome TEXT NOT NULL DEFAULT 'unknown',
                last_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(domain, site_type, selector_scope, field_name, candidate_key)
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def _normalize_domain(value: str | None) -> str:
    return (value or "").strip().lower()


def _candidate_key(candidate: SelectorCandidate) -> str:
    return "|".join(
        [
            str(candidate.kind or ""),
            str(candidate.value or ""),
            str(candidate.attr or ""),
            str(candidate.target or ""),
        ]
    )


def _candidate_score(item: dict[str, Any]) -> tuple[int, int, str]:
    success_count = int(item.get("success_count") or 0)
    fail_count = int(item.get("fail_count") or 0)
    last_seen_at = str(item.get("last_seen_at") or "")
    return (success_count - fail_count, success_count, last_seen_at)


def _dedupe_candidates(candidates: list[SelectorCandidate]) -> list[SelectorCandidate]:
    result: list[SelectorCandidate] = []
    seen: set[str] = set()

    for candidate in candidates:
        key = _candidate_key(candidate)
        if key in seen:
            continue
        seen.add(key)
        result.append(candidate)

    return result


def fetch_selector_feedback(domain: str, site_type: str | None = None) -> list[dict[str, Any]]:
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
                    candidate_key,
                    candidate_json,
                    success_count,
                    fail_count,
                    last_outcome,
                    last_seen_at,
                    created_at
                FROM domain_selector_feedback
                WHERE domain = ? AND site_type = ?
                ORDER BY success_count DESC, fail_count ASC, last_seen_at DESC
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
                    candidate_key,
                    candidate_json,
                    success_count,
                    fail_count,
                    last_outcome,
                    last_seen_at,
                    created_at
                FROM domain_selector_feedback
                WHERE domain = ?
                ORDER BY success_count DESC, fail_count ASC, last_seen_at DESC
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
                "candidate_key": row["candidate_key"],
                "candidate": json.loads(row["candidate_json"]),
                "success_count": int(row["success_count"]),
                "fail_count": int(row["fail_count"]),
                "last_outcome": row["last_outcome"],
                "last_seen_at": row["last_seen_at"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]
    finally:
        conn.close()


def upsert_selector_feedback(
    *,
    domain: str,
    site_type: str,
    selector_scope: str,
    field_name: str,
    candidate: SelectorCandidate,
    outcome: str,
) -> None:
    normalized_domain = _normalize_domain(domain)
    if not normalized_domain or not field_name:
        return

    candidate_json = json.dumps(candidate.model_dump(mode="json"), ensure_ascii=False)
    candidate_key = _candidate_key(candidate)

    success_inc = 1 if outcome == "success" else 0
    fail_inc = 1 if outcome == "failure" else 0

    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO domain_selector_feedback (
                domain,
                site_type,
                selector_scope,
                field_name,
                candidate_key,
                candidate_json,
                success_count,
                fail_count,
                last_outcome,
                last_seen_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(domain, site_type, selector_scope, field_name, candidate_key)
            DO UPDATE SET
                candidate_json = excluded.candidate_json,
                success_count = domain_selector_feedback.success_count + ?,
                fail_count = domain_selector_feedback.fail_count + ?,
                last_outcome = excluded.last_outcome,
                last_seen_at = CURRENT_TIMESTAMP
            """,
            (
                normalized_domain,
                site_type or "unknown",
                selector_scope,
                field_name,
                candidate_key,
                candidate_json,
                success_inc,
                fail_inc,
                outcome,
                success_inc,
                fail_inc,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def _iter_config_selector_candidates(config: ScraperConfig) -> list[tuple[str, str, SelectorCandidate]]:
    result: list[tuple[str, str, SelectorCandidate]] = []

    if config.listing_selector_plan:
        for field_plan in config.listing_selector_plan.field_selector_plans or []:
            for candidate in field_plan.selectors or []:
                result.append(("listing", field_plan.field_name, candidate))

    if config.detail_selector_plan:
        for field_plan in config.detail_selector_plan.field_selector_plans or []:
            for candidate in field_plan.selectors or []:
                result.append(("detail", field_plan.field_name, candidate))

    return result


def remember_selector_learning_feedback(
    *,
    config: ScraperConfig,
    targets_analysis: list[SiteTargetExploration],
    runner_result: RunnerResult,
    cleaning_result: CleaningResult,
) -> None:
    candidates = _iter_config_selector_candidates(config)
    if not candidates:
        return

    success_like = (
        runner_result.status == "ok"
        and cleaning_result.status in {"ok", "partial"}
        and cleaning_result.quality_report.output_records > 0
    )

    selector_success_like = (
        success_like
        and (
            runner_result.stats.selector_used_count > 0
            or runner_result.stats.detail_fetch_success_count > 0
        )
    )

    outcome = "success" if selector_success_like else "failure"

    seen_domains: set[str] = set()
    for target in targets_analysis:
        domain = _normalize_domain(target.domain)
        if not domain or domain in seen_domains:
            continue
        seen_domains.add(domain)

        for selector_scope, field_name, candidate in candidates:
            upsert_selector_feedback(
                domain=domain,
                site_type=target.site_type,
                selector_scope=selector_scope,
                field_name=field_name,
                candidate=candidate,
                outcome=outcome,
            )


def _apply_learning_for_scope(
    *,
    plans: list[FieldSelectorPlan],
    memories: list[dict[str, Any]],
    selector_scope: str,
    source_type: str,
) -> list[FieldSelectorPlan]:
    grouped: dict[str, list[dict[str, Any]]] = {}

    for item in memories:
        if item.get("selector_scope") != selector_scope:
            continue
        field_name = str(item.get("field_name") or "").strip()
        if not field_name:
            continue
        grouped.setdefault(field_name, []).append(item)

    existing_by_field = {plan.field_name: plan for plan in plans}

    for field_name, rows in grouped.items():
        learned_candidates: list[SelectorCandidate] = []
        rows_sorted = sorted(rows, key=_candidate_score, reverse=True)

        for row in rows_sorted:
            raw_candidate = row.get("candidate")
            if not isinstance(raw_candidate, dict):
                continue
            try:
                learned_candidates.append(SelectorCandidate.model_validate(raw_candidate))
            except Exception:
                continue

        learned_candidates = _dedupe_candidates(learned_candidates)
        if not learned_candidates:
            continue

        if field_name in existing_by_field:
            current_plan = existing_by_field[field_name]
            merged = _dedupe_candidates(learned_candidates + list(current_plan.selectors or []))
            current_plan.selectors = merged
        else:
            new_plan = FieldSelectorPlan(
                field_name=field_name,
                source_type=source_type,
                selectors=learned_candidates,
                fallback_to_heuristics=True,
            )
            plans.append(new_plan)
            existing_by_field[field_name] = new_plan

    return plans


def apply_selector_learning_to_config(
    *,
    config: ScraperConfig,
    targets_analysis: list[SiteTargetExploration],
) -> ScraperConfig:
    for target in targets_analysis:
        domain = _normalize_domain(target.domain)
        if not domain:
            continue

        memories = fetch_selector_feedback(domain=domain, site_type=target.site_type)
        if not memories:
            continue

        if config.listing_selector_plan is None:
            config.listing_selector_plan = ListingSelectorPlan()

        if config.detail_selector_plan is None:
            config.detail_selector_plan = DetailSelectorPlan()

        listing_plans = list(config.listing_selector_plan.field_selector_plans or [])
        detail_plans = list(config.detail_selector_plan.field_selector_plans or [])

        listing_plans = _apply_learning_for_scope(
            plans=listing_plans,
            memories=memories,
            selector_scope="listing",
            source_type="listing_page",
        )
        detail_plans = _apply_learning_for_scope(
            plans=detail_plans,
            memories=memories,
            selector_scope="detail",
            source_type="detail_page",
        )

        config.listing_selector_plan.field_selector_plans = listing_plans
        config.detail_selector_plan.field_selector_plans = detail_plans

        learned_listing = sum(1 for item in memories if item.get("selector_scope") == "listing")
        learned_detail = sum(1 for item in memories if item.get("selector_scope") == "detail")
        learned_total = learned_listing + learned_detail

        if learned_total > 0:
            config.notes.append(
                f"{SELECTOR_LEARNING_NOTE_PREFIX} domain={domain}, site_type={target.site_type}, "
                f"learned_total={learned_total}, listing={learned_listing}, detail={learned_detail}."
            )

    config.notes = list(dict.fromkeys(config.notes))
    return config


def count_selector_learning_hits(config: ScraperConfig) -> int:
    return sum(
        1 for item in config.notes
        if str(item).startswith(SELECTOR_LEARNING_NOTE_PREFIX)
    )


# ============================================================
# AUTO LEARNING ENTRYPOINT FOR UniversalHtmlRunner
# ============================================================

URL_FIELD_NAMES = {"url", "link", "source_url", "website"}
NAME_FIELD_NAMES = {"name", "title", "product_name", "company_name"}
PRICE_FIELD_NAMES = {"price", "amount", "cost"}
DETAIL_FIELD_NAMES = {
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
EMAIL_FIELD_NAMES = {"email", "contact_email"}
PHONE_FIELD_NAMES = {"phone", "contact_phone", "mobile"}
LOCATION_FIELD_NAMES = {"location", "city", "address"}
CATEGORY_FIELD_NAMES = {"category", "type", "industry"}

PRICE_RE = re.compile(r"[$€£¥]\s?\d[\d\s,.\u00A0]*|\d[\d\s,.\u00A0]*\s?(usd|eur|gbp|uah|грн)", re.I)
EMAIL_RE = re.compile(r"[\w.\-+]+@[\w.\-]+\.\w+")
PHONE_RE = re.compile(r"\+?\d[\d\s().-]{6,}\d")


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    text = re.sub(r"\s+", " ", str(value)).strip()
    return text or None


def _safe_select(node: Tag | BeautifulSoup, selector: str) -> list[Tag]:
    try:
        return list(node.select(selector))
    except Exception:
        return []


def _safe_select_one(node: Tag | BeautifulSoup, selector: str) -> Tag | None:
    try:
        return node.select_one(selector)
    except Exception:
        return None


def _tag_signature(tag: Tag) -> str:
    classes = sorted(tag.get("class", []))[:4]
    class_part = ".".join(classes) if classes else ""
    return f"{tag.name}|{class_part}"


def _find_repeating_entity_nodes(soup: BeautifulSoup) -> list[Tag]:
    candidates: list[tuple[float, int, list[Tag]]] = []

    for parent in soup.find_all(["main", "section", "div", "ul", "ol", "table", "tbody", "body"]):
        children = [child for child in parent.find_all(recursive=False) if isinstance(child, Tag)]
        if len(children) < 3:
            continue

        grouped: dict[str, list[Tag]] = {}
        for child in children:
            grouped.setdefault(_tag_signature(child), []).append(child)

        for group in grouped.values():
            if len(group) < 3:
                continue

            avg_text_len = sum(len(_clean_text(item.get_text(" ", strip=True)) or "") for item in group) / len(group)
            link_count = sum(1 for item in group if item.select_one("a[href]"))
            score = 0.0
            if avg_text_len >= 20:
                score += 2.0
            if link_count >= max(1, len(group) // 2):
                score += 2.0

            sample_classes = " ".join(group[0].get("class", [])).lower()
            if any(token in sample_classes for token in ("product", "item", "card", "listing", "result", "job", "offer", "quote")):
                score += 2.0

            score += min(len(group), 20) * 0.1
            candidates.append((score, len(group), group))

    if not candidates:
        return []

    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    best_group = candidates[0][2]

    filtered: list[Tag] = []
    for tag in best_group:
        text = _clean_text(tag.get_text(" ", strip=True))
        if text and len(text) >= 8:
            filtered.append(tag)

    return filtered


def _build_container_candidate(nodes: list[Tag]) -> list[SelectorCandidate]:
    if not nodes:
        return []

    first = nodes[0]
    selectors: list[str] = []

    classes = [cls for cls in first.get("class", []) if cls]
    if classes:
        selectors.append(f"{first.name}.{'.'.join(classes[:2])}")

    selectors.append(first.name)

    result: list[SelectorCandidate] = []
    seen: set[str] = set()
    for selector in selectors:
        if selector in seen:
            continue
        seen.add(selector)
        result.append(
            SelectorCandidate(
                kind="css",
                value=selector,
                target="text",
                confidence=0.7 if "." in selector else 0.45,
                notes="auto-learned listing container selector",
            )
        )
    return result


def _text_matches(node: Tag, expected: str) -> bool:
    expected_clean = (_clean_text(expected) or "").lower()
    if not expected_clean:
        return False

    node_text = (_clean_text(node.get_text(" ", strip=True)) or "").lower()
    if not node_text:
        return False

    if expected_clean in node_text:
        return True

    if len(expected_clean) >= 12 and node_text in expected_clean:
        return True

    return False


def _attr_matches(node: Tag, attr: str, expected: str) -> bool:
    expected_clean = (_clean_text(expected) or "").lower()
    if not expected_clean:
        return False

    raw = node.get(attr)
    if raw is None:
        return False

    actual = (_clean_text(str(raw)) or "").lower()
    if not actual:
        return False

    return expected_clean in actual or actual in expected_clean


def _collect_candidate_votes(
    nodes: list[Tag],
    field_name: str,
    expected_values: list[str],
) -> list[SelectorCandidate]:
    votes: dict[str, tuple[SelectorCandidate, int]] = {}

    if not nodes or not expected_values:
        return []

    expected_values = [_clean_text(v) for v in expected_values]
    expected_values = [v for v in expected_values if v]

    if not expected_values:
        return []

    for node, expected in zip(nodes, expected_values):
        if not expected:
            continue

        for candidate in _candidate_pool_for_field(field_name):
            matched = False

            if candidate.target == "text":
                found = _safe_select_one(node, candidate.value)
                if found and _text_matches(found, expected):
                    matched = True

            elif candidate.target == "attr" and candidate.attr:
                found = _safe_select_one(node, candidate.value)
                if found and _attr_matches(found, candidate.attr, expected):
                    matched = True

            if matched:
                key = _candidate_key(candidate)
                existing = votes.get(key)
                if existing is None:
                    votes[key] = (candidate, 1)
                else:
                    votes[key] = (existing[0], existing[1] + 1)

    ranked = sorted(votes.values(), key=lambda item: item[1], reverse=True)

    result: list[SelectorCandidate] = []
    for candidate, score in ranked[:4]:
        candidate.confidence = min(0.99, 0.45 + (score * 0.15))
        result.append(candidate)

    return _dedupe_candidates(result)


def _candidate_pool_for_field(field_name: str) -> list[SelectorCandidate]:
    lowered = field_name.lower()
    pool: list[SelectorCandidate] = []

    if lowered in NAME_FIELD_NAMES:
        selectors = [
            ("h1", "text", None),
            ("h2", "text", None),
            ("h3", "text", None),
            ("h4", "text", None),
            (".title", "text", None),
            (".name", "text", None),
            (".product-title", "text", None),
            ("a[title]", "attr", "title"),
            ("a[href]", "text", None),
            (".text", "text", None),   # quotes.toscrape
            ("blockquote", "text", None),
        ]

    elif lowered in URL_FIELD_NAMES:
        selectors = [
            ("a[href]", "attr", "href"),
            ("h2 a[href]", "attr", "href"),
            ("h3 a[href]", "attr", "href"),
            (".title a[href]", "attr", "href"),
        ]

    elif lowered in PRICE_FIELD_NAMES:
        selectors = [
            (".price", "text", None),
            (".price_color", "text", None),
            ("[class*=price]", "text", None),
            ("[data-price]", "attr", "data-price"),
        ]

    elif lowered in DETAIL_FIELD_NAMES:
        selectors = [
            (".description", "text", None),
            (".summary", "text", None),
            ("p", "text", None),
            ("[itemprop=description]", "text", None),
            ("small.author", "text", None),  # quotes.toscrape author-as-details fallback
        ]

    elif lowered in EMAIL_FIELD_NAMES:
        selectors = [
            ("a[href^='mailto:']", "attr", "href"),
            (".email", "text", None),
        ]

    elif lowered in PHONE_FIELD_NAMES:
        selectors = [
            ("a[href^='tel:']", "attr", "href"),
            (".phone", "text", None),
            (".mobile", "text", None),
        ]

    elif lowered in LOCATION_FIELD_NAMES:
        selectors = [
            (".location", "text", None),
            (".city", "text", None),
            (".address", "text", None),
            ("[class*=location]", "text", None),
            ("[class*=address]", "text", None),
        ]

    elif lowered in CATEGORY_FIELD_NAMES:
        selectors = [
            (".category", "text", None),
            (".type", "text", None),
            (".industry", "text", None),
            ("[class*=category]", "text", None),
            ("[class*=type]", "text", None),
            ("a.tag", "text", None),
        ]

    else:
        selectors = [
            (".title", "text", None),
            (".name", "text", None),
            ("p", "text", None),
            ("span", "text", None),
            ("a[href]", "text", None),
        ]

    for selector, target, attr in selectors:
        pool.append(
            SelectorCandidate(
                kind="css",
                value=selector,
                attr=attr,
                target=target,
                confidence=0.5,
                notes="auto-learned selector candidate",
            )
        )

    return pool


def _normalize_record_value(field_name: str, value: Any) -> str | None:
    text = _clean_text(value)
    if not text:
        return None

    lowered = field_name.lower()

    if lowered in URL_FIELD_NAMES:
        return text

    if lowered in EMAIL_FIELD_NAMES:
        m = EMAIL_RE.search(text)
        return m.group(0) if m else text

    if lowered in PHONE_FIELD_NAMES:
        m = PHONE_RE.search(text)
        return m.group(0) if m else text

    if lowered in PRICE_FIELD_NAMES:
        m = PRICE_RE.search(text)
        return m.group(0) if m else text

    return text


def learn_listing_selector_plan(
    *,
    html: str,
    records: list[dict],
    desired_fields: list[str],
) -> ListingSelectorPlan | None:
    """
    Lightweight auto-learning used by UniversalHtmlRunner.

    It looks at the already extracted records, finds repeating entity nodes,
    and tries to infer per-field selectors that reproduce those values.
    """
    if not html or not records or not desired_fields:
        return None

    soup = BeautifulSoup(html, "lxml")
    entity_nodes = _find_repeating_entity_nodes(soup)
    if not entity_nodes:
        return None

    usable_count = min(len(entity_nodes), len(records))
    if usable_count < 2:
        return None

    entity_nodes = entity_nodes[:usable_count]
    aligned_records = records[:usable_count]

    field_selector_plans: list[FieldSelectorPlan] = []

    for field_name in desired_fields:
        expected_values: list[str] = []

        for record in aligned_records:
            normalized = _normalize_record_value(field_name, record.get(field_name))
            if normalized:
                expected_values.append(normalized)
            else:
                expected_values.append("")

        candidates = _collect_candidate_votes(entity_nodes, field_name, expected_values)
        if not candidates:
            continue

        field_selector_plans.append(
            FieldSelectorPlan(
                field_name=field_name,
                source_type="listing_page",
                selectors=candidates,
                fallback_to_heuristics=True,
            )
        )

    if not field_selector_plans:
        return None

    container_selectors = _build_container_candidate(entity_nodes)

    link_selectors = [
        SelectorCandidate(
            kind="css",
            value="a[href]",
            attr="href",
            target="attr",
            confidence=0.6,
            notes="generic learned link selector",
        )
    ]

    title_selectors = [
        SelectorCandidate(kind="css", value="h2", target="text", confidence=0.5, notes="generic learned title selector"),
        SelectorCandidate(kind="css", value="h3", target="text", confidence=0.5, notes="generic learned title selector"),
        SelectorCandidate(kind="css", value=".title", target="text", confidence=0.55, notes="generic learned title selector"),
        SelectorCandidate(kind="css", value=".name", target="text", confidence=0.55, notes="generic learned title selector"),
        SelectorCandidate(kind="css", value="a[title]", attr="title", target="attr", confidence=0.55, notes="generic learned title selector"),
    ]

    price_selectors = [
        SelectorCandidate(kind="css", value=".price", target="text", confidence=0.55, notes="generic learned price selector"),
        SelectorCandidate(kind="css", value=".price_color", target="text", confidence=0.55, notes="generic learned price selector"),
        SelectorCandidate(kind="css", value="[class*=price]", target="text", confidence=0.5, notes="generic learned price selector"),
    ]

    return ListingSelectorPlan(
        container_selectors=_dedupe_candidates(container_selectors),
        link_selectors=_dedupe_candidates(link_selectors),
        title_selectors=_dedupe_candidates(title_selectors),
        price_selectors=_dedupe_candidates(price_selectors),
        field_selector_plans=field_selector_plans,
    )