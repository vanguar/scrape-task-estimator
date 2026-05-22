from __future__ import annotations
from urllib.parse import urlparse
from app.api_utils import is_weak_api_url
from app.selector_learning import apply_selector_learning_to_config, count_selector_learning_hits
from app.knowledge_memory import apply_domain_memory_to_config, count_memory_hits
from app.selector_memory import apply_selector_memory_to_config, count_selector_memory_hits
from app.self_healing import (
    apply_failure_memory_to_config,
    count_failure_memory_hits,
    count_recovery_actions,
)
from app.schemas import EvaluationReport
from app.schemas_explorer import SiteExplorationResult, SiteTargetExploration
from app.task_config import TaskConfig
from app.schemas_builder import (
    ApiExtractionPlan,
    ApiFieldMap,
    FieldPlan,
    ListingTraversalPlan,
    PaginationSelectorPlan,
    RunnerHints,
    ScraperBuildResult,
    ScraperConfig,
    SelectorCandidate,
    ListingSelectorPlan,
)


DETAIL_LIKE_FIELDS = {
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

URL_LIKE_FIELDS = {"url", "link", "source_url", "website"}
EMAIL_LIKE_FIELDS = {"email", "contact_email"}
PHONE_LIKE_FIELDS = {"phone", "contact_phone", "mobile"}
PRICE_LIKE_FIELDS = {"price", "amount", "cost"}
NAME_LIKE_FIELDS = {"name", "title", "company_name", "product_name"}
LOCATION_LIKE_FIELDS = {"location", "city", "address"}
CATEGORY_LIKE_FIELDS = {"category", "type", "industry"}

LISTING_CONTAINER_HINTS = [
    "article",
    ".product",
    ".product-item",
    ".card",
    ".listing",
    ".result",
    ".job",
    ".offer",
    "li article",
    "div[class*=item]",
    "div[class*=card]",
]

TITLE_SELECTOR_HINTS = [
    "h1",
    "h2",
    "h3",
    ".title",
    ".name",
    ".product-title",
    "a[title]",
]

URL_SELECTOR_HINTS = [
    "a[href]",
    "h2 a",
    "h3 a",
    ".card a",
]

PRICE_SELECTOR_HINTS = [
    ".price",
    ".price_color",
    "[class*=price]",
    "[data-price]",
]

DESCRIPTION_SELECTOR_HINTS = [
    "[itemprop=description]",
    ".description",
    ".product-description",
    ".job-description",
    ".company-description",
    "article p",
    "main p",
]

EMAIL_SELECTOR_HINTS = [
    "a[href^='mailto:']",
]

PHONE_SELECTOR_HINTS = [
    "a[href^='tel:']",
]

LOCATION_SELECTOR_HINTS = [
    ".location",
    ".city",
    ".address",
    "[class*=location]",
    "[class*=address]",
]

CATEGORY_SELECTOR_HINTS = [
    ".category",
    ".type",
    ".industry",
    "[class*=category]",
    "[class*=type]",
]


class Agent3ScraperBuilder:
    """
    Agent 3 converts:
      EvaluationReport + SiteExplorationResult
    into:
      ScraperBuildResult
    """

    def build(
        self,
        evaluation: EvaluationReport,
        exploration: SiteExplorationResult,
    ) -> ScraperBuildResult:
        config = self._build_config(evaluation, exploration)
        runner_hints = self._build_runner_hints(config, exploration, evaluation)
        if evaluation.task_config:
            config, runner_hints = self._apply_task_config(
                config, runner_hints, evaluation.task_config
            )
        warnings = self._build_warnings(exploration, config)
        confidence = self._build_confidence(exploration, warnings)
        summary = self._build_summary(config, runner_hints, warnings)

        return ScraperBuildResult(
            config=config,
            runner_hints=runner_hints,
            build_confidence=confidence,
            builder_summary=summary,
            warnings=warnings,
        )

    def _build_config(
        self,
        evaluation: EvaluationReport,
        exploration: SiteExplorationResult,
    ) -> ScraperConfig:
        domains: list[str] = []
        start_urls: list[str] = []
        listing_candidates: list[str] = []
        detail_candidates: list[str] = []
        api_candidates: list[str] = []
        embedded_candidates: list[str] = []
        blockers: list[str] = []
        notes: list[str] = []

        for target in exploration.targets_analysis:
            if target.domain and target.domain not in domains:
                domains.append(target.domain)

            start_url = target.final_url or target.url
            if start_url and start_url not in start_urls:
                start_urls.append(start_url)

            for item in target.listing_pages_detected:
                if item not in listing_candidates:
                    listing_candidates.append(item)

            for item in target.detail_pages_detected:
                if item not in detail_candidates:
                    detail_candidates.append(item)

            for item in target.possible_api_endpoints:
                if item not in api_candidates:
                    api_candidates.append(item)

            for item in target.possible_embedded_data_sources:
                if item not in embedded_candidates:
                    embedded_candidates.append(item)

            for item in target.blockers:
                if item not in blockers:
                    blockers.append(item)

            for item in target.extraction_path_notes:
                if item not in notes:
                    notes.append(item)

            for item in self._build_selector_minded_notes(target):
                if item not in notes:
                    notes.append(item)

        traversal = self._build_traversal_plan(evaluation, exploration)
        desired_fields = list(evaluation.desired_fields)
        field_plans = self._build_field_plans(evaluation, exploration)
        api_extraction_plan = self._build_api_extraction_plan(
            evaluation=evaluation,
            exploration=exploration,
            api_candidates=api_candidates,
        )

        for risk in evaluation.risks:
            if risk not in notes:
                notes.append(risk)

        if exploration.cross_target_risks:
            for risk in exploration.cross_target_risks:
                if risk not in notes:
                    notes.append(risk)

        if exploration.recommended_global_strategy:
            notes.append(f"Global strategy hint: {exploration.recommended_global_strategy}.")
        if evaluation.task_text:
            notes.append(f"Semantic task brief: {evaluation.task_text}")    

        config = ScraperConfig(
            target_domains=domains,
            start_urls=start_urls,
            runtime_mode=self._pick_runtime_mode(exploration),
            traversal_mode=traversal.traversal_mode,
            pagination_mode=traversal.pagination_mode,
            listing_page_candidates=listing_candidates,
            detail_page_candidates=detail_candidates,
            api_candidates=api_candidates,
            embedded_data_candidates=embedded_candidates,
            desired_fields=desired_fields,
            field_plans=field_plans,
            api_extraction_plan=api_extraction_plan,
            validation_rules=evaluation.execution_brief_for_agent_2.validation_rules,
            blockers=blockers,
            notes=list(dict.fromkeys(notes)),
        )

        config = apply_domain_memory_to_config(
            config=config,
            targets_analysis=exploration.targets_analysis,
        )
        config = apply_failure_memory_to_config(
            config=config,
            targets_analysis=exploration.targets_analysis,
        )
        config = apply_selector_memory_to_config(
            config=config,
            targets_analysis=exploration.targets_analysis,
        )
        config = apply_selector_learning_to_config(
            config=config,
            targets_analysis=exploration.targets_analysis,
        )
        return config

    def _build_traversal_plan(
        self,
        evaluation: EvaluationReport,
        exploration: SiteExplorationResult,
    ) -> ListingTraversalPlan:
        start_urls: list[str] = []
        listing_pages: list[str] = []
        detail_required = evaluation.execution_brief_for_agent_2.detail_pages_required

        pagination_mode = "unknown"
        traversal_mode = "manual_review"

        for target in exploration.targets_analysis:
            start_url = target.final_url or target.url
            if start_url and start_url not in start_urls:
                start_urls.append(start_url)

            for item in target.listing_pages_detected:
                if item not in listing_pages:
                    listing_pages.append(item)

            if pagination_mode == "unknown" and target.pagination_type != "unknown":
                pagination_mode = target.pagination_type

            if target.recommended_extraction_mode == "api_first":
                traversal_mode = "api_collection"
            elif target.recommended_extraction_mode == "document_parse_first":
                traversal_mode = "document_parse"
            elif target.recommended_extraction_mode == "html_table_extract":
                traversal_mode = "single_page_table"
            elif target.recommended_extraction_mode == "html_listing_then_detail":
                traversal_mode = "listing_then_detail" if detail_required else "listing_only"
            elif target.recommended_extraction_mode == "browser_first":
                traversal_mode = "listing_then_detail" if detail_required else "listing_only"

        if traversal_mode == "manual_review":
            has_table = any(item.signal_summary.has_table_hint for item in exploration.targets_analysis)
            has_listing = any(item.signal_summary.has_listing_hint for item in exploration.targets_analysis)

            if has_table and not detail_required:
                traversal_mode = "single_page_table"
            elif has_listing or listing_pages:
                traversal_mode = "listing_then_detail" if detail_required else "listing_only"

        # ВАЖНО:
        # раньше тут unknown -> none, и этим мы намертво отключали pagination discovery в runner.
        # теперь "none" ставим только там, где listing traversal нам реально не нужен.
        if pagination_mode == "unknown":
            if traversal_mode in {"listing_then_detail", "listing_only"} and (start_urls or listing_pages):
                pagination_mode = "unknown"
            else:
                pagination_mode = "none"

        return ListingTraversalPlan(
            start_urls=start_urls,
            listing_pages=listing_pages,
            detail_pages_required=detail_required,
            pagination_mode=pagination_mode,
            traversal_mode=traversal_mode,
        )

    def _build_field_plans(
        self,
        evaluation: EvaluationReport,
        exploration: SiteExplorationResult,
    ) -> list[FieldPlan]:
        desired_fields = list(evaluation.desired_fields)
        field_plans: list[FieldPlan] = []

        detail_required = evaluation.execution_brief_for_agent_2.detail_pages_required
        has_api = any(
            self._is_strong_api_endpoint_url(t.final_url or t.url)
            or any(self._is_strong_api_endpoint_url(candidate) for candidate in (t.possible_api_endpoints or []))
            for t in exploration.targets_analysis
        )
        has_embedded = any(t.possible_embedded_data_sources for t in exploration.targets_analysis)
        has_table = any(t.signal_summary.has_table_hint for t in exploration.targets_analysis)

        for field in desired_fields:
            lowered = field.lower()

            source_type = "listing_page"
            extraction_hint = "Extract from visible HTML listing card or row."
            normalization_hint = None
            required = False

            if lowered in DETAIL_LIKE_FIELDS:
                source_type = "detail_page" if detail_required else "listing_page"
                extraction_hint = (
                    "Prefer detail-page semantic text extraction. "
                    f"Selector hints: {', '.join(DESCRIPTION_SELECTOR_HINTS)}."
                )
                normalization_hint = "Clean whitespace and preserve semantic text."
                required = True

            elif lowered in URL_LIKE_FIELDS:
                source_type = "listing_page"
                extraction_hint = (
                    "Resolve href into absolute canonical URL. "
                    f"Selector hints: {', '.join(URL_SELECTOR_HINTS)}."
                )
                normalization_hint = "Absolute URL normalization."
                required = True

            elif lowered in EMAIL_LIKE_FIELDS:
                if has_api:
                    source_type = "api_response"
                    extraction_hint = "Prefer API/JSON field mapping for email when available; otherwise mailto extraction on detail pages."
                else:
                    source_type = "detail_page" if detail_required else "listing_page"
                    extraction_hint = (
                        "Extract visible email or mailto link. "
                        f"Selector hints: {', '.join(EMAIL_SELECTOR_HINTS)}."
                    )
                normalization_hint = "Lowercase and validate email-like format."

            elif lowered in PHONE_LIKE_FIELDS:
                if has_api:
                    source_type = "api_response"
                    extraction_hint = "Prefer API/JSON field mapping for phone when available; otherwise tel extraction."
                else:
                    source_type = "detail_page" if detail_required else "listing_page"
                    extraction_hint = (
                        "Extract visible phone or tel link. "
                        f"Selector hints: {', '.join(PHONE_SELECTOR_HINTS)}."
                    )
                normalization_hint = "Normalize spacing and country formatting."

            elif lowered in PRICE_LIKE_FIELDS:
                if has_api:
                    source_type = "api_response"
                    extraction_hint = "Prefer API/JSON price field mapping."
                else:
                    source_type = "listing_page"
                    extraction_hint = (
                        "Extract displayed price text and currency symbol. "
                        f"Selector hints: {', '.join(PRICE_SELECTOR_HINTS)}."
                    )
                normalization_hint = "Normalize numeric amount and currency."
                required = True

            elif lowered in NAME_LIKE_FIELDS:
                if has_table:
                    source_type = "table"
                    extraction_hint = "Prefer table cell extraction when rows are stable."
                elif has_embedded and not detail_required:
                    source_type = "json_ld"
                    extraction_hint = "Prefer embedded JSON/JSON-LD name/title field if available; otherwise visible title node."
                else:
                    source_type = "listing_page"
                    extraction_hint = (
                        "Extract visible entity name/title. "
                        f"Selector hints: {', '.join(TITLE_SELECTOR_HINTS)}."
                    )
                normalization_hint = "Trim whitespace and normalize casing."
                required = True

            elif lowered in LOCATION_LIKE_FIELDS:
                if has_api:
                    source_type = "api_response"
                    extraction_hint = "Prefer API/JSON address or location fields."
                elif has_table:
                    source_type = "table"
                    extraction_hint = "Prefer table-cell extraction for location-like columns."
                else:
                    source_type = "detail_page" if detail_required else "listing_page"
                    extraction_hint = (
                        "Prefer explicit location/address nodes when available. "
                        f"Selector hints: {', '.join(LOCATION_SELECTOR_HINTS)}."
                    )
                normalization_hint = "Trim whitespace and keep user-visible locality/address."

            elif lowered in CATEGORY_LIKE_FIELDS:
                if has_api:
                    source_type = "api_response"
                    extraction_hint = "Prefer API/JSON category/type fields."
                elif has_embedded:
                    source_type = "json_ld"
                    extraction_hint = "Prefer embedded JSON/JSON-LD category/type when available."
                else:
                    source_type = "listing_page"
                    extraction_hint = (
                        "Prefer visible category/type labels. "
                        f"Selector hints: {', '.join(CATEGORY_SELECTOR_HINTS)}."
                    )
                normalization_hint = "Trim whitespace and normalize simple labels."

            else:
                if has_api:
                    source_type = "api_response"
                    extraction_hint = "Prefer API/JSON field mapping if available."
                elif has_embedded:
                    source_type = "json_ld"
                    extraction_hint = "Prefer embedded JSON/JSON-LD field mapping if available."
                elif has_table:
                    source_type = "table"
                    extraction_hint = "Prefer table cell extraction if the page exposes tabular rows."
                elif detail_required:
                    source_type = "detail_page"
                    extraction_hint = "Prefer detail-page extraction for completeness."
                else:
                    source_type = "listing_page"
                    extraction_hint = "Extract from the most stable visible HTML node."

            field_plans.append(
                FieldPlan(
                    field_name=field,
                    source_type=source_type,
                    extraction_hint=extraction_hint,
                    required=required,
                    normalization_hint=normalization_hint,
                )
            )

        return field_plans

    def _pick_runtime_mode(self, exploration: SiteExplorationResult) -> str:
        modes = {item.recommended_extraction_mode for item in exploration.targets_analysis}

        strong_api_urls: list[str] = []
        for item in exploration.targets_analysis:
            start_url = item.final_url or item.url
            if self._is_strong_api_endpoint_url(start_url):
                strong_api_urls.append(start_url)

            for candidate in item.possible_api_endpoints or []:
                if self._is_strong_api_endpoint_url(candidate):
                    strong_api_urls.append(candidate)

        has_strong_api = bool(strong_api_urls)
        has_browser = "browser_first" in modes

        if has_browser and has_strong_api:
            return "hybrid"
        if has_strong_api:
            return "api"
        if has_browser:
            return "browser"
        if "document_parse_first" in modes:
            return "document"

        return "http"
    
    def _is_weak_generic_api_endpoint(self, url: str | None) -> bool:
        return is_weak_api_url(url)


    def _is_strong_api_endpoint_url(self, url: str | None) -> bool:
        lowered = str(url or "").strip().lower()
        if not lowered:
            return False

        if self._is_weak_generic_api_endpoint(lowered):
            return False

        parsed = urlparse(lowered)
        path = (parsed.path or "/").strip().lower()
        query = (parsed.query or "").strip().lower()

        if lowered.endswith(".json") or ".json?" in lowered:
            return True

        if "/api/" in path:
            return True

        if path.startswith("/graphql/") or "/graphql/" in path:
            return True

        if "format=json" in query or "output=json" in query or "view=json" in query:
            return True

        return False


    def _looks_like_html_listing_url(self, url: str | None) -> bool:
        lowered = str(url or "").strip().lower()
        if not lowered:
            return False

        if self._is_strong_api_endpoint_url(lowered):
            return False

        parsed = urlparse(lowered)
        path = (parsed.path or "/").strip().lower()

        listing_markers = (
            "/products",
            "/items",
            "/results",
            "/search",
            "/list",
            "/catalog",
            "/category",
            "/collections",
        )

        return any(marker in path for marker in listing_markers)

    def _score_api_candidate(
        self,
        candidate: str,
        start_urls: list[str],
    ) -> int:
        lowered = str(candidate or "").strip().lower()
        if not lowered:
            return -999

        score = 0

        if self._is_strong_api_endpoint_url(candidate):
            score += 120

        if candidate in start_urls:
            if self._is_strong_api_endpoint_url(candidate):
                score += 40
            else:
                score -= 50

        if self._looks_like_html_listing_url(candidate):
            score -= 40

        if lowered.endswith(".json") or ".json?" in lowered:
            score += 15

        if any(token in lowered for token in ("page=", "offset=", "limit=", "cursor=", "skip=")):
            score += 12

        for bad in ("/docs", "swagger", "openapi", "redoc"):
            if bad in lowered:
                score -= 80

        return score

    def _choose_best_api_candidate(
        self,
        api_candidates: list[str],
        start_urls: list[str],
    ) -> str | None:
        if not api_candidates:
            return None

        ranked = sorted(
            api_candidates,
            key=lambda item: self._score_api_candidate(item, start_urls),
            reverse=True,
        )

        best = ranked[0]
        best_score = self._score_api_candidate(best, start_urls)

        if best_score <= 0:
            return None

        return best

    def _build_api_extraction_plan(
        self,
        evaluation: EvaluationReport,
        exploration: SiteExplorationResult,
        api_candidates: list[str],
    ) -> ApiExtractionPlan | None:
        start_urls: list[str] = []
        for target in exploration.targets_analysis:
            start_url = target.final_url or target.url
            if start_url and start_url not in start_urls:
                start_urls.append(start_url)

        # Stage 2 hardening:
        # do NOT promote plain HTML listing URLs like /products or /search
        # into API endpoint_url.
        direct_api_start_urls = [
            url for url in start_urls
            if self._is_strong_api_endpoint_url(url)
        ]

        endpoint_url = direct_api_start_urls[0] if direct_api_start_urls else None

        if endpoint_url is None:
            endpoint_url = self._choose_best_api_candidate(
                api_candidates=api_candidates,
                start_urls=start_urls,
            )

        if endpoint_url is None:
            return None

        pagination_mode = "none"
        page_param = None
        limit_param = None
        offset_param = None
        page_size = None
        records_path = None

        field_maps = self._build_api_field_maps(evaluation.desired_fields)

        return ApiExtractionPlan(
            endpoint_url=endpoint_url,
            records_path=records_path,
            pagination_mode=pagination_mode,
            page_param=page_param,
            limit_param=limit_param,
            offset_param=offset_param,
            page_start=1,
            page_size=page_size,
            field_maps=field_maps,
        )

    def _build_api_field_maps(self, desired_fields: list[str]) -> list[ApiFieldMap]:
        result: list[ApiFieldMap] = []

        for field in desired_fields:
            lowered = field.lower()

            if lowered in NAME_LIKE_FIELDS:
                source_key = "title"
            elif lowered in URL_LIKE_FIELDS:
                source_key = "url"
            elif lowered in PRICE_LIKE_FIELDS:
                source_key = "price"
            elif lowered in DETAIL_LIKE_FIELDS:
                source_key = "description"
            elif lowered in EMAIL_LIKE_FIELDS:
                source_key = "email"
            elif lowered in PHONE_LIKE_FIELDS:
                source_key = "phone"
            elif lowered in LOCATION_LIKE_FIELDS:
                source_key = "location"
            elif lowered in CATEGORY_LIKE_FIELDS:
                source_key = "category"
            else:
                source_key = lowered

            result.append(ApiFieldMap(field_name=field, source_key=source_key))

        return result
    
    def _resolve_max_pages_soft_limit(
        self,
        config: ScraperConfig,
        exploration: SiteExplorationResult,
        evaluation: EvaluationReport,
    ) -> int:
        run_scope = evaluation.run_scope or "standard"

        if run_scope == "quick":
            return 2

        if run_scope == "full":
            return 300

        max_pages_soft_limit = 50
        if "large_volume_scope" in evaluation.task_analysis.scope_signals:
            max_pages_soft_limit = 300
        elif any(item.signal_summary.has_pagination_hint for item in exploration.targets_analysis):
            max_pages_soft_limit = 100
        elif len(config.start_urls) > 3:
            max_pages_soft_limit = 80

        return max_pages_soft_limit

    def _build_runner_hints(
        self,
        config: ScraperConfig,
        exploration: SiteExplorationResult,
        evaluation: EvaluationReport,
    ) -> RunnerHints:
        use_browser = config.runtime_mode in ("browser", "hybrid")
        use_api_first = config.runtime_mode in ("api", "hybrid")
        use_embedded_json_first = any(config.embedded_data_candidates)

        max_pages_soft_limit = self._resolve_max_pages_soft_limit(
            config=config,
            exploration=exploration,
            evaluation=evaluation,
        )

        polite_delay_ms = 1200
        if any("anti_bot" in blocker for blocker in config.blockers):
            polite_delay_ms = 2500
        elif len(config.target_domains) > 1:
            polite_delay_ms = 1500

        store_debug_samples = (
            evaluation.complexity.level in ("hard", "expert")
            or use_browser
            or "anti_bot_detected" in config.blockers
        )

        return RunnerHints(
            runtime_mode=config.runtime_mode,
            use_browser=use_browser,
            use_api_first=use_api_first,
            use_embedded_json_first=use_embedded_json_first,
            polite_delay_ms=polite_delay_ms,
            max_pages_soft_limit=max_pages_soft_limit,
            store_raw_html=True,
            store_debug_samples=store_debug_samples,
        )

    def _build_warnings(
        self,
        exploration: SiteExplorationResult,
        config: ScraperConfig,
    ) -> list[str]:
        warnings: list[str] = []

        if not config.start_urls:
            warnings.append("No start URLs were resolved for the scraper config.")

        if "probe_error" in config.blockers:
            warnings.append("At least one target had a probe error; scraper config may require manual correction.")

        if "login_required" in config.blockers:
            warnings.append("Authenticated access may block normal scraping flow.")

        if "anti_bot_detected" in config.blockers:
            warnings.append("Anti-bot signals detected; runtime should remain conservative.")

        if config.runtime_mode == "browser":
            warnings.append("Browser runtime is slower and more fragile than pure HTTP/API scraping.")

        if config.runtime_mode == "api" and not config.api_extraction_plan:
            warnings.append("API runtime was selected but api_extraction_plan was not built.")

        if not config.field_plans:
            warnings.append("No field plan was generated.")

        if all(item.site_type == "unknown" for item in exploration.targets_analysis):
            warnings.append("Site type classification is weak; expect more manual adjustment.")

        if config.traversal_mode == "manual_review":
            warnings.append("Traversal mode remained manual_review; downstream runner may need fallback heuristics.")

        if len(config.target_domains) > 1:
            warnings.append("Multiple domains detected; field consistency and normalization may vary across targets.")

        memory_hits = count_memory_hits(config)
        if memory_hits > 0:
            warnings.append(f"Knowledge memory reused for {memory_hits} domain(s).")

        selector_memory_hits = count_selector_memory_hits(config)
        if selector_memory_hits > 0:
            warnings.append(f"Selector memory reused for {selector_memory_hits} domain(s).")

        selector_learning_hits = count_selector_learning_hits(config)
        if selector_learning_hits > 0:
            warnings.append(f"Selector learning reused for {selector_learning_hits} domain(s).")    

        failure_hits = count_failure_memory_hits(config)
        if failure_hits > 0:
            warnings.append(f"Self-healing reused failure memory for {failure_hits} domain(s).")

        recovery_actions = count_recovery_actions(config)
        if recovery_actions > 0:
            warnings.append(f"Self-healing applied {recovery_actions} recovery action(s) to the current config.")

        return warnings

    def _build_confidence(
        self,
        exploration: SiteExplorationResult,
        warnings: list[str],
    ) -> str:
        if not exploration.targets_analysis:
            return "low"

        blocker_count = sum(len(item.blockers) for item in exploration.targets_analysis)

        if blocker_count == 0 and len(warnings) <= 1:
            return "high"
        if blocker_count <= 2 and len(warnings) <= 4:
            return "medium"
        return "low"

    def _build_summary(
        self,
        config: ScraperConfig,
        runner_hints: RunnerHints,
        warnings: list[str],
    ) -> str:
        memory_hits = count_memory_hits(config)
        selector_memory_hits = count_selector_memory_hits(config)
        selector_learning_hits = count_selector_learning_hits(config)
        failure_memory_hits = count_failure_memory_hits(config)
        recovery_actions = count_recovery_actions(config)

        return (
            f"Built scraper config for {len(config.target_domains)} domain(s); "
            f"runtime={runner_hints.runtime_mode}, "
            f"traversal={config.traversal_mode}, "
            f"pagination={config.pagination_mode}, "
            f"fields={len(config.field_plans)}, "
            f"api_candidates={len(config.api_candidates)}, "
            f"embedded_candidates={len(config.embedded_data_candidates)}, "
            f"memory_hits={memory_hits}, "
            f"selector_memory_hits={selector_memory_hits}, "
            f"selector_learning_hits={selector_learning_hits}, "
            f"failure_memory_hits={failure_memory_hits}, "
            f"recovery_actions={recovery_actions}, "
            f"warnings={len(warnings)}."
        )

    def _build_selector_minded_notes(self, target: SiteTargetExploration) -> list[str]:
        notes: list[str] = []

        if target.signal_summary.has_listing_hint:
            notes.append(
                "Listing selector hints: "
                + ", ".join(LISTING_CONTAINER_HINTS)
                + "."
            )

        if target.signal_summary.has_detail_page_hint:
            notes.append(
                "Detail selector hints: "
                + ", ".join(DESCRIPTION_SELECTOR_HINTS + EMAIL_SELECTOR_HINTS + PHONE_SELECTOR_HINTS)
                + "."
            )

        if target.pagination_type == "next_button":
            notes.append("Pagination selector hints: li.next a, a[rel=next], .pagination a.")
        elif target.pagination_type == "query_param":
            notes.append("Pagination pattern hints: ?page=, &page=, &p=.")
        elif target.pagination_type == "path_segment":
            notes.append("Pagination pattern hints: /page/2, /p/2 style path traversal.")

        if target.signal_summary.has_table_hint:
            notes.append("Table extraction is plausible; prefer stable row/cell mapping before generic card extraction.")

        if target.possible_embedded_data_sources:
            notes.append("Embedded JSON should be checked before fragile selector-only extraction.")

        if target.possible_api_endpoints:
            notes.append("API candidates detected; build API-first execution plan before HTML fallback.")

        return notes

    def _apply_task_config(
        self,
        config: ScraperConfig,
        runner_hints: RunnerHints,
        task_config: TaskConfig,
    ) -> tuple[ScraperConfig, RunnerHints]:
        applied: list[str] = []

        if task_config.runtime:
            rt = task_config.runtime
            if rt.mode:
                config.runtime_mode = rt.mode
                runner_hints.runtime_mode = rt.mode
                runner_hints.use_browser = rt.mode in ("browser", "hybrid")
                runner_hints.use_api_first = rt.mode in ("api", "hybrid")
                if rt.mode == "api" and config.traversal_mode not in ("api_collection",):
                    config.traversal_mode = "api_collection"
                applied.append(f"runtime_mode={rt.mode}")
            if rt.max_pages is not None:
                runner_hints.max_pages_soft_limit = rt.max_pages
                applied.append(f"max_pages={rt.max_pages}")
            if rt.polite_delay_ms is not None:
                runner_hints.polite_delay_ms = rt.polite_delay_ms
                applied.append(f"polite_delay_ms={rt.polite_delay_ms}")

        if task_config.api:
            api = task_config.api
            field_maps = [
                ApiFieldMap(field_name=field, source_key=source_key)
                for field, source_key in (api.field_maps or {}).items()
            ]
            if not field_maps:
                field_maps = self._build_api_field_maps(config.desired_fields)

            config.api_extraction_plan = ApiExtractionPlan(
                endpoint_url=api.endpoint,
                records_path=api.records_path,
                pagination_mode=api.pagination_mode,
                page_param=api.page_param,
                limit_param=api.limit_param,
                offset_param=api.offset_param,
                page_start=api.page_start,
                page_size=api.page_size,
                field_maps=field_maps,
            )
            if config.runtime_mode not in ("api", "hybrid"):
                config.runtime_mode = "api"
                runner_hints.runtime_mode = "api"
                runner_hints.use_api_first = True
                runner_hints.use_browser = False
                config.traversal_mode = "api_collection"
            if api.endpoint not in config.api_candidates:
                config.api_candidates.insert(0, api.endpoint)
            applied.append(f"api_endpoint={api.endpoint}")

        if task_config.selectors:
            sel = task_config.selectors
            if sel.listing_container:
                config.listing_selector_plan = ListingSelectorPlan(
                    container_selectors=[
                        SelectorCandidate(
                            kind="css",
                            value=sel.listing_container,
                            confidence=1.0,
                            notes="from task_config",
                        )
                    ]
                )
                applied.append(f"listing_container={sel.listing_container}")
            if sel.pagination_next:
                config.pagination_selector_plan = PaginationSelectorPlan(
                    mode="next_button",
                    selectors=[
                        SelectorCandidate(
                            kind="css",
                            value=sel.pagination_next,
                            confidence=1.0,
                            notes="from task_config",
                        )
                    ],
                )
                applied.append(f"pagination_next={sel.pagination_next}")

        if task_config.field_overrides:
            existing = {plan.field_name: plan for plan in config.field_plans}
            for field_name, override in task_config.field_overrides.items():
                plan = existing.get(field_name)
                if plan is None:
                    plan = FieldPlan(
                        field_name=field_name,
                        source_type="unknown",
                        extraction_hint="",
                    )
                    config.field_plans.append(plan)
                    existing[field_name] = plan

                if override.source_type:
                    plan.source_type = override.source_type
                if override.selector_hints:
                    plan.extraction_hint = (
                        "Selector hints from task_config: "
                        + ", ".join(override.selector_hints)
                        + ". "
                        + plan.extraction_hint
                    )
                if override.normalization_hint is not None:
                    plan.normalization_hint = override.normalization_hint
                if override.required is not None:
                    plan.required = override.required

            applied.append(f"field_overrides={list(task_config.field_overrides.keys())}")

        if applied:
            config.notes.append(
                "task_config applied: " + ", ".join(applied) + "."
            )
            config.notes = list(dict.fromkeys(config.notes))

        return config, runner_hints