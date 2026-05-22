from __future__ import annotations
from urllib.parse import urlparse
from app.agent4_runner import Agent4Runner
from app.agent5_cleaner import Agent5Cleaner
from app.schemas_builder import ScraperBuildResult
from app.strategy_contract import StrategyDecision, StrategyTrialResult
from app.strategy_scoring import build_trial_metrics, pick_best_trial
from app.strategy_trial_builder import build_trial_variants


WEAK_GENERIC_PATHS = {
    "/api",
    "/api/v1",
    "/api/v2",
    "/api/v3",
    "/graphql",
    "/api/graphql",
    "/wp-json",
}


def _is_weak_generic_endpoint(url: str) -> bool:
    """
    Returns True if the URL is a generic platform/CMS endpoint that
    should not be considered a strong API signal.
    """
    parsed = urlparse(url)
    path = (parsed.path or "/").strip().lower().rstrip("/")

    if path in WEAK_GENERIC_PATHS:
        return True

    if path.startswith("/wp-json"):
        return True

    return False


class StrategyValidator:
    """
    Agent 3.5

    Runs a cheap mini-trial for several extraction strategies and chooses
    the best runtime path by actual extraction quality, not only heuristics.
    """

    def __init__(self) -> None:
        self.runner = Agent4Runner()
        self.cleaner = Agent5Cleaner()

    def _required_fields(self, build_result: ScraperBuildResult) -> set[str]:
        result: set[str] = set()
        for field_plan in build_result.config.field_plans:
            if field_plan.required:
                result.add(field_plan.field_name)
        return result

    def _apply_decision_to_build_result(
        self,
        build_result: ScraperBuildResult,
        decision: StrategyDecision,
    ) -> ScraperBuildResult:
        chosen_runtime = decision.chosen_runtime_mode

        build_result.config.runtime_mode = chosen_runtime
        build_result.runner_hints.runtime_mode = chosen_runtime
        build_result.runner_hints.use_browser = chosen_runtime in {"browser", "hybrid"}
        build_result.runner_hints.use_api_first = chosen_runtime in {"api", "hybrid"}

        build_result.runner_hints.use_embedded_json_first = (
            decision.chosen_strategy == "embedded_json_trial"
        )
        build_result.config.notes.append(
            f"Strategy judge selected {decision.chosen_strategy} "
            f"with runtime_mode={decision.chosen_runtime_mode}. Reason: {decision.reason}"
        )
        build_result.config.notes = list(dict.fromkeys(build_result.config.notes))
        return build_result
    
    def _is_strong_api_first_case(self, build_result: ScraperBuildResult) -> bool:
        config = build_result.config
        notes_blob = " ".join(config.notes or []).lower()
        plan = config.api_extraction_plan

        if config.runtime_mode != "api":
            return False

        if plan is None:
            return False

        endpoint = str(plan.endpoint_url or "").lower().strip()

        if not endpoint or endpoint == "embedded_json":
            return False

        if _is_weak_generic_endpoint(endpoint):
            return False

        signals = 0

        if endpoint and any(token in endpoint for token in (
            "/products", "/items", "/results", "/search", "/list",
            "/catalog", "/users", "/quotes", ".json",
        )):
            signals += 1

        if plan.records_path:
            signals += 1

        if len(plan.field_maps or []) >= 2:
            signals += 1

        if plan.pagination_mode in {"page_param", "offset_limit", "cursor"}:
            signals += 1

        if "api discovery promoted runtime_mode=api" in notes_blob:
            signals += 1

        if "api discovery best candidate:" in notes_blob:
            signals += 1

        return signals >= 2
    
    def _is_known_antibot_browser_first(self, build_result: ScraperBuildResult) -> bool:
        """
        Returns True when the domain is a known anti-bot site pre-classified as
        browser_first.  In that case running html/embedded trials is pointless
        (they will always be blocked) and the browser_trial itself is expensive
        enough to hit the strategy_validate timeout without proxies.

        The correct action is to skip all trials and go directly to browser mode.
        """
        config = build_result.config
        blockers = {str(b).lower() for b in (config.blockers or [])}
        if "known_antibot_domain" not in blockers:
            return False
        return config.runtime_mode in {"browser", "hybrid"}

    async def validate(
        self,
        build_result: ScraperBuildResult,
    ) -> tuple[ScraperBuildResult, StrategyDecision]:

        # Known anti-bot / browser_first shortcut.
        # For domains like Amazon, LinkedIn, Airbnb the exploration stage already
        # classified the site as known_antibot_domain + browser_first.  Running
        # strategy trials here is wasteful: the http/embedded trials will always
        # return 0 records (WAF block), and the browser_trial alone is slow
        # enough to exceed the strategy_validate stage timeout without proxies.
        # Skip straight to browser — the operator already sees the [KNOWN HARD DOMAIN]
        # warning in the response.
        if self._is_known_antibot_browser_first(build_result):
            decision = StrategyDecision(
                chosen_strategy="browser_shortcut",
                chosen_runtime_mode=build_result.config.runtime_mode,
                reason=(
                    "Skipped strategy mini-trials: domain is classified as "
                    "known_antibot_domain with browser_first extraction mode. "
                    "HTTP/embedded trials would always be blocked; browser trial "
                    "alone risks exceeding the stage timeout. "
                    "Going directly to browser runtime."
                ),
                compared=[],
            )
            build_result = self._apply_decision_to_build_result(build_result, decision)
            # Force listing_only: without rotating residential proxies detail-page
            # navigation on anti-bot domains triggers per-page WAF challenges, each
            # adding 10-30s of overhead and reliably hitting the run-stage timeout.
            if build_result.config.traversal_mode == "listing_then_detail":
                build_result.config.traversal_mode = "listing_only"
                build_result.config.notes.append(
                    "browser_shortcut: traversal_mode overridden listing_then_detail -> listing_only "
                    "to avoid per-detail-page WAF challenges on known_antibot_domain."
                )
            return build_result, decision

        # 🔥 API shortcut (вставить вот этот блок)
        if self._is_strong_api_first_case(build_result):
            decision = StrategyDecision(
                chosen_strategy="api_shortcut",
                chosen_runtime_mode="api",
                reason=(
                    "Skipped multi-strategy mini-trials because strong API-first signal detected."
                ),
                compared=[],
            )
            build_result = self._apply_decision_to_build_result(build_result, decision)
            return build_result, decision

        # 👇 дальше твой старый код как был
        variants = build_trial_variants(build_result)

        if not variants:
            decision = StrategyDecision(
                chosen_strategy="no_trial_variants",
                chosen_runtime_mode=build_result.config.runtime_mode,
                reason="No trial variants could be built, original build_result kept as-is.",
                compared=[],
            )
            return build_result, decision

        desired_fields = list(build_result.config.desired_fields)
        required_fields = self._required_fields(build_result)

        compared: list[StrategyTrialResult] = []

        for strategy_name, trial_build in variants:
            runner_result = await self.runner.run(trial_build)
            cleaning_result = self.cleaner.clean(runner_result)

            metrics = build_trial_metrics(
                strategy_name=strategy_name,
                runtime_mode=trial_build.config.runtime_mode,
                desired_fields=desired_fields,
                required_fields=required_fields,
                runner_result=runner_result,
                cleaning_result=cleaning_result,
            )

            compared.append(
                StrategyTrialResult(
                    strategy_name=strategy_name,
                    runtime_mode=trial_build.config.runtime_mode,
                    status=runner_result.status,
                    metrics=metrics,
                    warnings=list(dict.fromkeys(cleaning_result.warnings))[:12],
                    errors=list(dict.fromkeys(cleaning_result.errors))[:12],
                    notes=[
                        f"embedded_first={trial_build.runner_hints.use_embedded_json_first}",
                        f"api_first={trial_build.runner_hints.use_api_first}",
                        f"use_browser={trial_build.runner_hints.use_browser}",
                        f"trial_start_urls={len(trial_build.config.start_urls)}",
                        f"trial_max_pages={trial_build.runner_hints.max_pages_soft_limit}",
                    ],
                )
            )

        best = pick_best_trial(compared)

        decision = StrategyDecision(
            chosen_strategy=best.strategy_name,
            chosen_runtime_mode=best.runtime_mode,
            reason=(
                f"Selected by strategy mini-trial. "
                f"quality_score={best.metrics.quality_score}, "
                f"required_coverage={best.metrics.required_fields_coverage}, "
                f"cleaned_records={best.metrics.cleaned_records}."
            ),
            compared=compared,
        )

        build_result = self._apply_decision_to_build_result(build_result, decision)
        return build_result, decision