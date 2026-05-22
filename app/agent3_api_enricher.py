from __future__ import annotations
from app.logging_utils import get_debug_sample_limit, log_debug_probe
import asyncio
import json
import re
from urllib.parse import urlparse
import sys
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright

from app.api_utils import is_weak_api_url
from app.explorer.api_discovery_contract import ApiDiscoveryCandidate
from app.explorer.api_discovery_engine import discover_api_candidates, _probe_candidate, _prune_noisy_results
from app.llm_field_mapper import enrich_field_maps_with_llm
from app.runner.http_client import RunnerHttpClient
from app.schemas_builder import ApiExtractionPlan, ApiFieldMap, ScraperBuildResult

SEMANTIC_TASK_BRIEF_PREFIX = "Semantic task brief: "


class Agent3ApiEnricher:
    """
    Post-build async enrichment step.

    It improves build_result.config.api_candidates and may create/replace
    api_extraction_plan if a stronger real API endpoint is discovered.
    """

    def _extract_task_brief(self, notes: list[str] | None) -> str:
        for note in notes or []:
            text = str(note or "")
            if text.startswith(SEMANTIC_TASK_BRIEF_PREFIX):
                return text[len(SEMANTIC_TASK_BRIEF_PREFIX):].strip()
        return ""

    def _contains_any_phrase(self, text: str, phrases: list[str]) -> bool:
        lowered = (text or "").lower()
        return any(phrase in lowered for phrase in phrases)

    def _build_semantic_overrides(
        self,
        desired_fields: list[str],
        task_text: str | None,
    ) -> dict[str, list[str]]:
        lowered_task = (task_text or "").lower()
        desired_lower = {str(field).lower() for field in desired_fields}
        overrides: dict[str, list[str]] = {}

        if self._contains_any_phrase(lowered_task, ["quote", "quotes", "quotation", "quote text"]):
            for field_name in ("title", "name"):
                overrides[field_name] = ["text", "quote", "quote_text", "quotation", "content", "body"]

        explicit_author_field = bool({"author", "writer", "creator", "speaker", "owner"} & desired_lower)
        if not explicit_author_field and self._contains_any_phrase(
            lowered_task,
            ["author", "authors", "writer", "writers", "creator", "creators", "speaker", "speakers", "owner"],
        ):
            for field_name in ("description", "content", "body", "text"):
                overrides[field_name] = ["author", "writer", "creator", "speaker", "owner", "name"]

        return overrides

    def _has_strong_existing_api_plan(self, config) -> bool:
        plan = config.api_extraction_plan
        if config.runtime_mode != "api":
            return False
        if plan is None:
            return False

        endpoint = str(plan.endpoint_url or "").strip().lower()
        if not endpoint:
            return False

        if endpoint == "embedded_json":
            return False

        weak_exact_or_suffixes = (
            "/wp-json",
            "/wp-json/",
            "/graphql",
            "/api",
            "/api/",
            "/api/v1",
            "/api/v1/",
        )
        if endpoint.endswith(weak_exact_or_suffixes):
            return False

        return True

    def _build_field_maps(
        self,
        desired_fields: list[str],
        sample_keys: list[str] | None = None,
        task_text: str | None = None,
    ) -> list[ApiFieldMap]:
        actual_keys = {str(key).lower(): str(key) for key in (sample_keys or [])}
        used_source_keys: set[str] = set()
        result: list[ApiFieldMap] = []
        semantic_overrides = self._build_semantic_overrides(desired_fields, task_text)

        alias_candidates = {
            "title": ["title", "name", "headline", "text", "label"],
            "name": ["name", "title", "headline", "text", "label"],
            "description": ["description", "summary", "content", "body", "text", "author"],
            "content": ["content", "body", "description", "summary", "text", "author"],
            "body": ["body", "content", "description", "summary", "text", "author"],
            "text": ["text", "content", "body", "description", "summary"],
            "author": ["author", "writer", "creator", "owner", "name"],
            "url": ["url", "link", "href", "source_url"],
            "link": ["link", "url", "href", "source_url"],
            "tags": ["tags", "tag_list", "labels", "categories"],
        }

        for field in desired_fields:
            lowered = str(field).lower()
            source_key = str(field)

            ordered_candidates: list[str] = []
            ordered_candidates.extend(semantic_overrides.get(lowered, []))
            if lowered not in semantic_overrides:
                ordered_candidates.append(lowered)
            ordered_candidates.extend(alias_candidates.get(lowered, []))

            seen_candidates: set[str] = set()
            ordered_candidates = [
                candidate
                for candidate in ordered_candidates
                if not (candidate.lower() in seen_candidates or seen_candidates.add(candidate.lower()))
            ]

            for candidate in ordered_candidates:
                actual = actual_keys.get(candidate.lower())
                if actual and actual.lower() not in used_source_keys:
                    source_key = actual
                    break

            if source_key == str(field) and lowered in actual_keys and lowered not in used_source_keys:
                source_key = actual_keys[lowered]

            used_source_keys.add(source_key.lower())
            result.append(ApiFieldMap(field_name=field, source_key=source_key))

        return result

    async def _enrich_field_maps_with_llm(
        self,
        field_maps: list[ApiFieldMap],
        sample_keys: list[str],
        task_text: str | None,
        api_key: str,
        config_notes: list[str],
    ) -> list[ApiFieldMap]:
        return await enrich_field_maps_with_llm(
            field_maps, sample_keys, task_text, api_key, config_notes
        )

    def _choose_best_candidate(self, discovered, start_url: str | None = None):
        if not discovered:
            return None

        promotable_candidates = [
            item for item in discovered
            if self._is_promotable_api_candidate(item)
        ]

        if not promotable_candidates:
            return None

        ranked = sorted(
            promotable_candidates,
            key=lambda item: self._best_candidate_sort_key(item, start_url),
            reverse=True,
        )
        return ranked[0]
    
    def _best_candidate_sort_key(
            self,
            item: ApiDiscoveryCandidate,
            start_url: str | None = None,
        ) -> tuple[bool, bool, float, int]:
            return (
                bool(item.looks_like_records_api),
                bool(item.looks_like_json),
                self._score_candidate_for_selection(item, start_url),
                len(item.sample_keys or []),
            )

        
    def _score_candidate_for_selection(
        self,
        item: ApiDiscoveryCandidate,
        start_url: str | None = None,
    ) -> float:
        score = float(item.score or 0.0)
        lowered = str(item.url or "").strip().lower()

        if not lowered:
            return score

        parsed_candidate = urlparse(lowered)
        candidate_path = parsed_candidate.path or "/"

        # penalize generic CMS / platform endpoints that often are valid JSON
        # but are not the domain-native data source for the requested target
        if candidate_path.startswith("/wp-json"):
            score -= 20.0

        if "/graphql" in candidate_path:
            score += 2.0

        if start_url:
            lowered_start = str(start_url).strip().lower()
            parsed_start = urlparse(lowered_start)
            start_path = parsed_start.path or "/"

            if parsed_candidate.netloc == parsed_start.netloc:
                score += 3.0

            start_segments = {
                segment
                for segment in start_path.strip("/").split("/")
                if segment
            }
            candidate_segments = {
                segment
                for segment in candidate_path.strip("/").split("/")
                if segment
            }

            shared_segments = start_segments & candidate_segments
            score += float(len(shared_segments)) * 4.0

            if start_path and start_path != "/" and candidate_path.startswith(start_path):
                score += 8.0

            if "/api/" in start_path and "/api/" in candidate_path:
                score += 6.0

            if start_path.rstrip("/") == candidate_path.rstrip("/"):
                score += 10.0

        if item.looks_like_records_api:
            score += 5.0
        if item.looks_like_json:
            score += 3.0

        return score

    def _infer_records_path(self, best) -> str | None:
        notes_blob = " ".join(best.notes or [])
        match = re.search(r"records_key=([a-zA-Z0-9_\-]+)", notes_blob)
        if match:
            return match.group(1)
        return None
    
    def _candidate_verdict(
        self,
        item: ApiDiscoveryCandidate,
        *,
        start_url: str | None = None,
        best_url: str | None = None,
    ) -> tuple[str, str, float]:
        selection_score = round(self._score_candidate_for_selection(item, start_url), 2)
        notes_blob = " ".join(item.notes or []).lower()

        if self._is_weak_generic_endpoint(item.url):
            return "rejected", "weak_generic_endpoint", selection_score

        if item.status_code is not None and item.status_code >= 400:
            return "rejected", f"http_{item.status_code}", selection_score

        if "js_scanned_no_api" in notes_blob:
            return "rejected", "js_scanned_no_api", selection_score

        if "non_json_response" in notes_blob:
            return "rejected", "non_json_response", selection_score

        if not item.looks_like_json:
            return "rejected", "not_json", selection_score

        if not item.looks_like_records_api:
            return "rejected", "not_records_api", selection_score

        if best_url and item.url == best_url:
            return "accepted", "selected_best_candidate", selection_score

        return "rejected", "lower_selection_score", selection_score

    def _append_candidate_debug_notes(
        self,
        config,
        discovered,
        *,
        start_url: str | None = None,
        best_url: str | None = None,
    ) -> None:
        for idx, item in enumerate(discovered[:8], start=1):
            verdict, reject_reason, selection_score = self._candidate_verdict(
                item,
                start_url=start_url,
                best_url=best_url,
            )

            config.notes.append(
                "API candidate "
                f"#{idx}: "
                f"url={item.url}, "
                f"source={item.source}, "
                f"score={item.score}, "
                f"selection_score={selection_score}, "
                f"verdict={verdict}, "
                f"reject_reason={reject_reason}, "
                f"status={item.status_code}, "
                f"content_type={item.content_type}, "
                f"json={item.looks_like_json}, "
                f"records_api={item.looks_like_records_api}, "
                f"sample_keys={item.sample_keys}, "
                f"pagination_hints={item.pagination_hints}, "
                f"notes={item.notes}"
            )

    def _is_same_domain(self, base_url: str, candidate_url: str) -> bool:
        try:
            return urlparse(base_url).netloc == urlparse(candidate_url).netloc
        except Exception:
            return False

    def _looks_like_browser_network_candidate(
        self,
        page_url: str,
        candidate_url: str,
        resource_type: str | None,
    ) -> bool:
        lowered = str(candidate_url or "").strip().lower()
        if not lowered.startswith(("http://", "https://")):
            return False

        if not self._is_same_domain(page_url, candidate_url):
            return False

        if lowered == str(page_url or "").strip().lower():
            return False

        static_suffixes = (
            ".js",
            ".css",
            ".png",
            ".jpg",
            ".jpeg",
            ".gif",
            ".svg",
            ".ico",
            ".woff",
            ".woff2",
            ".ttf",
            ".map",
        )
        if any(lowered.endswith(suffix) for suffix in static_suffixes):
            return False

        rt = str(resource_type or "").strip().lower()
        if rt in {"xhr", "fetch"}:
            return True

        return any(
            token in lowered
            for token in (
                "/api/",
                "/graphql",
                ".json",
                "page=",
                "offset=",
                "limit=",
                "cursor=",
                "/search",
                "/list",
                "/results",
                "/items",
                "/products",
                "/quotes",
                "/feed",
            )
        )

    def _score_browser_network_candidate(
        self,
        candidate_url: str,
        resource_type: str | None,
    ) -> float:
        lowered = str(candidate_url or "").lower()
        rt = str(resource_type or "").lower()

        score = 6.0

        if rt in {"xhr", "fetch"}:
            score += 6.0
        if "/api/" in lowered:
            score += 5.0
        if "graphql" in lowered:
            score += 4.0
        if lowered.endswith(".json") or ".json?" in lowered:
            score += 4.0
        if any(token in lowered for token in ("page=", "offset=", "limit=", "cursor=")):
            score += 2.0
        if any(token in lowered for token in ("/results", "/items", "/products", "/quotes", "/search", "/list", "/feed")):
            score += 2.0

        return score

    def _candidate_sort_key(self, item: ApiDiscoveryCandidate) -> tuple[bool, bool, float, int]:
        return (
            bool(item.looks_like_records_api),
            bool(item.looks_like_json),
            float(item.score or 0.0),
            len(item.sample_keys or []),
        )

    def _merge_discovered_candidates(
        self,
        *groups: list[ApiDiscoveryCandidate],
    ) -> list[ApiDiscoveryCandidate]:
        best_by_url: dict[str, ApiDiscoveryCandidate] = {}

        for group in groups:
            for item in group or []:
                existing = best_by_url.get(item.url)
                if existing is None or self._candidate_sort_key(item) > self._candidate_sort_key(existing):
                    best_by_url[item.url] = item

        merged = list(best_by_url.values())
        merged.sort(key=self._candidate_sort_key, reverse=True)
        return merged
    
    def _is_weak_generic_endpoint(self, url: str) -> bool:
        return is_weak_api_url(url)
    
    def _is_promotable_api_candidate(self, item: ApiDiscoveryCandidate) -> bool:
        if item is None:
            return False

        if self._is_weak_generic_endpoint(item.url):
            return False

        if item.status_code is not None and item.status_code >= 400:
            return False

        notes_blob = " ".join(item.notes or []).lower()
        if "non_json_response" in notes_blob:
            return False
        if "js_scanned_no_api" in notes_blob:
            return False

        if not item.looks_like_json:
            return False

        if not item.looks_like_records_api:
            return False

        return True
    
    def _classify_embedded_json_records(
        self,
        records: list[dict],
        desired_fields: list[str],
    ) -> tuple[bool, str]:
        dict_records = [item for item in (records or []) if isinstance(item, dict)]
        if not dict_records:
            return False, "no_embedded_dict_records"

        sample = dict_records[: min(20, len(dict_records))]
        desired_lower = {
            str(field).strip().lower()
            for field in (desired_fields or [])
            if str(field).strip()
        }

        seo_only_types = {
            "listitem",
            "breadcrumblist",
            "website",
            "organization",
            "webpage",
            "collectionpage",
            "searchresultspage",
        }

        generic_entity_keys = {
            "id",
            "slug",
            "url",
            "link",
            "href",
            "@id",
            "name",
            "title",
            "headline",
            "description",
            "summary",
            "content",
            "body",
            "text",
            "price",
            "amount",
            "cost",
            "image",
            "images",
            "location",
            "city",
            "address",
            "category",
            "type",
            "email",
            "phone",
        }

        navigation_signature_keys = {"@type", "position", "name", "item"}

        navigation_like_count = 0
        seo_type_count = 0
        desired_overlap_count = 0
        generic_entity_hit_count = 0
        rich_record_count = 0

        for item in sample:
            keys_lower = {
                str(key).strip().lower()
                for key in item.keys()
                if str(key).strip()
            }

            if not keys_lower:
                continue

            raw_type = item.get("@type") or item.get("type")
            type_name = str(raw_type or "").strip().lower()

            if type_name in seo_only_types:
                seo_type_count += 1

            if keys_lower.issubset(navigation_signature_keys):
                navigation_like_count += 1

            if desired_lower and (keys_lower & desired_lower):
                desired_overlap_count += 1

            if keys_lower & generic_entity_keys:
                generic_entity_hit_count += 1

            scalar_like_values = 0
            for value in item.values():
                if isinstance(value, (str, int, float, bool)) or value is None:
                    scalar_like_values += 1

            if scalar_like_values >= 3 and len(keys_lower) >= 3:
                rich_record_count += 1

        sample_size = max(1, len(sample))

        if navigation_like_count >= max(3, sample_size // 2):
            return False, "breadcrumb_embedded_json"

        if seo_type_count >= max(3, sample_size // 2) and generic_entity_hit_count < max(2, sample_size // 3):
            return False, "seo_structured_data_embedded_json"

        if (
            desired_overlap_count == 0
            and generic_entity_hit_count < max(2, sample_size // 3)
            and rich_record_count < max(2, sample_size // 3)
        ):
            return False, "non_entity_embedded_json"

        return True, "promotable_embedded_json"

    async def _discover_browser_network_candidates(
        self,
        page_url: str,
        limit: int = 8,
    ) -> list[ApiDiscoveryCandidate]:
        observed: list[tuple[str, str, int | None]] = []
        first_candidate_seen = asyncio.Event()

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()

            async def route_handler(route) -> None:
                try:
                    rt = str(route.request.resource_type or "").strip().lower()
                    if rt in {"image", "media", "font", "stylesheet"}:
                        await route.abort()
                        return
                except Exception:
                    pass

                await route.continue_()

            def on_response(response) -> None:
                try:
                    candidate_url = response.url
                    resource_type = str(response.request.resource_type or "")
                    status_code = int(response.status)

                    observed.append((candidate_url, resource_type, status_code))

                    if self._looks_like_browser_network_candidate(
                        page_url,
                        candidate_url,
                        resource_type,
                    ):
                        first_candidate_seen.set()

                except Exception:
                    pass

            page.on("response", on_response)
            await page.route("**/*", route_handler)

            try:
                await page.goto(page_url, wait_until="domcontentloaded", timeout=45000)

                if first_candidate_seen.is_set():
                    await page.wait_for_timeout(250)
                else:
                    try:
                        await asyncio.wait_for(first_candidate_seen.wait(), timeout=2.5)
                        await page.wait_for_timeout(250)
                    except asyncio.TimeoutError:
                        try:
                            await page.wait_for_load_state("networkidle", timeout=2500)
                        except PlaywrightTimeoutError:
                            pass

                        await page.wait_for_timeout(300)
            finally:
                try:
                    await page.unroute("**/*", route_handler)
                except Exception:
                    pass

                await page.close()
                await browser.close()

        seeds: list[tuple[str, str]] = []
        seen_urls: set[str] = set()

        for candidate_url, resource_type, _status in observed:
            if not self._looks_like_browser_network_candidate(page_url, candidate_url, resource_type):
                continue

            if candidate_url in seen_urls:
                continue

            seen_urls.add(candidate_url)
            seeds.append((candidate_url, resource_type))

        results: list[ApiDiscoveryCandidate] = []

        for candidate_url, resource_type in seeds[:limit]:
            probed = await _probe_candidate(
                candidate_url,
                "browser_network",
                self._score_browser_network_candidate(candidate_url, resource_type),
                page_url=page_url,
            )
            probed.notes.append(f"browser_resource_type={resource_type}")
            results.append(probed)

        return self._merge_discovered_candidates(results)[:limit]

    async def enrich(self, build_result: ScraperBuildResult) -> ScraperBuildResult:
        config = build_result.config

        if self._has_strong_existing_api_plan(config):
            config.notes.append(
                "API discovery enrichment skipped: existing api_extraction_plan is already strong enough."
            )
            config.notes = list(dict.fromkeys(config.notes))
            return build_result

        try:
            from app.config import settings
            _llm_api_key = settings.openai_api_key or ""
        except Exception:
            _llm_api_key = ""

        task_brief = self._extract_task_brief(config.notes)

        if not config.start_urls:
            return build_result

        start_url = config.start_urls[0]

        try:
            async with RunnerHttpClient(polite_delay_ms=200) as client:
                status_code, final_url, html = await client.fetch_text(start_url)
        except Exception as exc:
            config.notes.append(
                f"API discovery enrichment skipped: fetch failed for {start_url}: {type(exc).__name__}."
            )
            config.notes = list(dict.fromkeys(config.notes))
            return build_result

        if status_code is None or status_code >= 400 or not html:
            config.notes.append(
                f"API discovery enrichment skipped: status={status_code} for {start_url}."
            )
            config.notes = list(dict.fromkeys(config.notes))
            return build_result

        discovered = await discover_api_candidates(final_url, html, limit=8)

        _has_spa_pattern = bool(
            re.search(r'<div[^>]+id=["\'](?:root|app|main)["\']', html, re.IGNORECASE)
            and not re.search(r'<(?:table|ul|ol|article|section)\b', html, re.IGNORECASE)
        )

        should_try_browser_network = (
            sys.platform != "win32"
            and (
                config.runtime_mode in {"browser", "hybrid"}
                or "js_rendering_required" in set(config.blockers or [])
                or any(
                    ("js-heavy" in str(note).lower()) or ("js heavy" in str(note).lower())
                    for note in (config.notes or [])
                )
                or _has_spa_pattern
            )
        )

        if sys.platform == "win32" and (
            config.runtime_mode in {"browser", "hybrid"}
            or "js_rendering_required" in set(config.blockers or [])
            or _has_spa_pattern
        ):
            config.notes.append(
                "Browser network discovery skipped on Windows because Playwright subprocess startup "
                "is unstable in the current environment."
            )

        if should_try_browser_network and not any(item.looks_like_records_api for item in discovered):
            try:
                browser_discovered = await self._discover_browser_network_candidates(final_url, limit=8)
            except Exception as exc:
                config.notes.append(
                    f"Browser network discovery skipped for {final_url}: {type(exc).__name__}."
                )
            else:
                if browser_discovered:
                    config.notes.append(
                        f"Browser network discovery found {len(browser_discovered)} candidate(s) on {final_url}."
                    )
                    discovered = self._merge_discovered_candidates(discovered, browser_discovered)
                    discovered = _prune_noisy_results(discovered)

        embedded_records = []

        script_blocks = re.findall(
            r"<script[^>]*>(.*?)</script>",
            html,
            re.DOTALL | re.IGNORECASE,
        )

        for block in script_blocks:
            block = block.strip()

            if len(block) < 200:
                continue

            try:
                json_match = re.search(r"(\[.*\]|\{.*\})", block, re.DOTALL)
                if not json_match:
                    continue

                candidate = json_match.group(0)
                data = json.loads(candidate)

                if isinstance(data, list):
                    dict_items = [item for item in data if isinstance(item, dict)]
                    if len(dict_items) > 3:
                        embedded_records.extend(dict_items)

                elif isinstance(data, dict):
                    for value in data.values():
                        if isinstance(value, list):
                            dict_items = [item for item in value if isinstance(item, dict)]
                            if len(dict_items) > 3:
                                embedded_records.extend(dict_items)

            except Exception:
                continue

        best_discovered = self._choose_best_candidate(discovered, start_url=start_url) if discovered else None
        should_promote_embedded_json = not (
            best_discovered is not None
            and best_discovered.looks_like_json
            and best_discovered.looks_like_records_api
        )

        if embedded_records and should_promote_embedded_json:
            config.notes.append(
                f"Embedded JSON detected with {len(embedded_records)} records candidate."
            )
            debug_limit = get_debug_sample_limit()

            log_debug_probe(
                "api_enricher_embedded_records_summary",
                embedded_records_count=len(embedded_records),
            )

            for i, rec in enumerate(embedded_records[:debug_limit]):
                log_debug_probe(
                    "api_enricher_embedded_record",
                    idx=i,
                    keys=list(rec.keys())[:10] if isinstance(rec, dict) else [],
                    sample=str(rec)[:300],
                )

            desired_fields = list(config.desired_fields)
            promotable_embedded_json, embedded_reject_reason = self._classify_embedded_json_records(
                embedded_records,
                desired_fields,
            )

            if not promotable_embedded_json:
                config.notes.append(
                    f"Embedded JSON detected but not promoted: api_plan_rejected_reason={embedded_reject_reason}."
                )
            else:
                sample_keys = (
                    list(embedded_records[0].keys())
                    if embedded_records and isinstance(embedded_records[0], dict)
                    else []
                )
                field_maps = self._build_field_maps(
                    desired_fields,
                    sample_keys,
                    task_text=task_brief,
                )
                field_maps = await self._enrich_field_maps_with_llm(
                    field_maps, sample_keys, task_brief, _llm_api_key, config.notes
                )

                config.api_extraction_plan = ApiExtractionPlan(
                    endpoint_url="embedded_json",
                    records_path=None,
                    pagination_mode="none",
                    field_maps=field_maps,
                )

                config.notes.append(
                    "Embedded JSON field maps resolved: "
                    + ", ".join(f"{item.field_name}->{item.source_key}" for item in field_maps)
                )

                config.runtime_mode = "api"
                build_result.runner_hints.runtime_mode = "api"
                build_result.runner_hints.use_api_first = True
                build_result.runner_hints.use_browser = False

                config.notes.append("Embedded JSON promoted to api runtime.")
                config.api_candidates = list(dict.fromkeys(config.api_candidates))
                config.notes = list(dict.fromkeys(config.notes))
                return build_result

        elif embedded_records:
            config.notes.append(
                "Embedded JSON detected but not promoted because a stronger real API candidate exists."
            )

        if not discovered:
            config.notes.append(f"API discovery enrichment found no candidates on {final_url}.")
            config.api_candidates = list(dict.fromkeys(config.api_candidates))
            config.notes = list(dict.fromkeys(config.notes))
            return build_result

        best = self._choose_best_candidate(discovered, start_url=start_url)

        if best is None and discovered:
            weak_urls = [item.url for item in discovered if self._is_weak_generic_endpoint(item.url)]
            if weak_urls:
                config.notes.append(
                    f"API discovery filtered {len(weak_urls)} weak generic endpoint(s): "
                    f"{', '.join(weak_urls[:3])}{'...' if len(weak_urls) > 3 else ''}. "
                    "No strong API candidate promoted."
                )

        self._append_candidate_debug_notes(
            config,
            discovered,
            start_url=start_url,
            best_url=best.url if best is not None else None,
        )

        promotable_urls: list[str] = []
        suppressed_urls: list[str] = []

        for item in discovered:
            if self._is_promotable_api_candidate(item):
                if item.url not in promotable_urls:
                    promotable_urls.append(item.url)
            else:
                if item.url not in suppressed_urls:
                    suppressed_urls.append(item.url)

        for url in promotable_urls:
            if url not in config.api_candidates:
                config.api_candidates.append(url)

        if suppressed_urls:
            config.notes.append(
                f"API discovery suppressed {len(suppressed_urls)} non-promotable candidate(s) "
                f"from config.api_candidates."
            )

        if best is not None:
            config.notes.append(
                f"API discovery best candidate: url={best.url}, source={best.source}, "
                f"score={best.score}, status={best.status_code}, content_type={best.content_type}, "
                f"json={best.looks_like_json}, records_api={best.looks_like_records_api}, "
                f"sample_keys={best.sample_keys}, pagination_hints={best.pagination_hints}, "
                f"notes={best.notes}."
            )

            pagination_mode = "none"
            if any(token in best.pagination_hints for token in ("page", "pages")):
                pagination_mode = "page_param"
            elif any(token in best.pagination_hints for token in ("offset", "limit")):
                pagination_mode = "offset_limit"

            desired_fields = list(config.desired_fields)
            records_path = self._infer_records_path(best)
            field_maps = self._build_field_maps(
                desired_fields,
                best.sample_keys,
                task_text=task_brief,
            )
            field_maps = await self._enrich_field_maps_with_llm(
                field_maps, best.sample_keys or [], task_brief, _llm_api_key, config.notes
            )

            config.api_extraction_plan = ApiExtractionPlan(
                endpoint_url=best.url,
                records_path=records_path,
                pagination_mode=pagination_mode,
                page_param="page" if pagination_mode == "page_param" else None,
                limit_param="limit" if pagination_mode == "offset_limit" else None,
                offset_param="offset" if pagination_mode == "offset_limit" else None,
                page_start=1,
                page_size=24 if pagination_mode == "offset_limit" else None,
                field_maps=field_maps,
            )

            config.notes.append(
                "API field maps resolved: "
                + ", ".join(f"{item.field_name}->{item.source_key}" for item in field_maps)
            )

            if config.runtime_mode in {"http", "browser", "hybrid"}:
                config.runtime_mode = "api"
                build_result.runner_hints.runtime_mode = "api"
                build_result.runner_hints.use_api_first = True
                build_result.runner_hints.use_browser = False

            config.notes.append(
                f"API discovery promoted runtime_mode={config.runtime_mode} "
                f"with endpoint={best.url}, records_path={records_path}, "
                f"pagination_mode={pagination_mode}."
            )
        else:
            config.notes.append(
                "API discovery found candidates, but none were promotable because all of them were "
                "weak, non-JSON, non-records, or returned failing HTTP statuses."
            )

        config.api_candidates = list(dict.fromkeys(config.api_candidates))
        config.notes = list(dict.fromkeys(config.notes))
        return build_result