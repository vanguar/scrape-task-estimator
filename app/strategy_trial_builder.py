from __future__ import annotations

from copy import deepcopy
from urllib.parse import urlparse

from app.schemas_builder import ScraperBuildResult


LONG_TEXT_FIELDS = {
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
    should not trigger api_trial.
    """
    parsed = urlparse(url)
    path = (parsed.path or "/").strip().lower().rstrip("/")

    if path in WEAK_GENERIC_PATHS:
        return True

    if path.startswith("/wp-json"):
        return True

    return False


def _has_strong_api_plan(config) -> bool:
    """
    Returns True only if api_extraction_plan exists AND is not a weak generic endpoint.
    """
    plan = config.api_extraction_plan
    if plan is None:
        return False

    endpoint = str(plan.endpoint_url or "").strip().lower()
    if not endpoint:
        return False

    if endpoint == "embedded_json":
        return False

    if _is_weak_generic_endpoint(endpoint):
        return False

    return True

def _clone_build_result(build_result: ScraperBuildResult) -> ScraperBuildResult:
    return deepcopy(build_result)


def _is_js_heavy_config(build_result: ScraperBuildResult) -> bool:
    config = build_result.config
    notes_blob = " ".join(config.notes or []).lower()
    blockers_blob = " ".join(config.blockers or []).lower()

    return (
        "js-heavy" in notes_blob
        or "js heavy" in notes_blob
        or "js_rendering_required" in blockers_blob
    )


def _needs_long_text_detail_trial(build_result: ScraperBuildResult) -> bool:
    config = build_result.config

    desired_fields = {str(field).lower() for field in (config.desired_fields or [])}
    if not desired_fields:
        desired_fields = {
            str(field_plan.field_name).lower()
            for field_plan in (config.field_plans or [])
        }

    needs_long_text = any(field in desired_fields for field in LONG_TEXT_FIELDS)
    return needs_long_text and config.traversal_mode == "listing_then_detail"


def _prepare_trial_variant(
    build_result: ScraperBuildResult,
    *,
    strategy_name: str,
    runtime_mode: str,
    use_api_first: bool = False,
    use_embedded_json_first: bool = False,
    use_browser: bool = False,
) -> tuple[str, ScraperBuildResult]:
    cloned = _clone_build_result(build_result)

    # Mini-trial only: small sample, cheap execution.
    cloned.config.start_urls = list(cloned.config.start_urls[:1])

    # Базовый trial всегда должен оставаться дешёвым.
    cloned.runner_hints.max_pages_soft_limit = 1

    # ВАЖНО:
    # Раньше мы всегда понижали listing_then_detail -> listing_only.
    # Это ломало честную оценку для long-text кейсов, где description/content
    # реально приходит только после detail-page enrichment.
    #
    # Теперь:
    # - для обычных кейсов оставляем cheap listing_only
    # - для long-text кейсов сохраняем listing_then_detail,
    #   но всё равно сильно ограничиваем trial по масштабу
    if cloned.config.traversal_mode == "listing_then_detail":
        if _needs_long_text_detail_trial(cloned):
            cloned.config.traversal_mode = "listing_then_detail"
            cloned.runner_hints.max_pages_soft_limit = 1
            cloned.config.notes.append(
                f"Strategy trial prepared with limited detail traversal: {strategy_name}"
            )
        else:
            cloned.config.traversal_mode = "listing_only"

    cloned.config.runtime_mode = runtime_mode
    cloned.runner_hints.runtime_mode = runtime_mode
    cloned.runner_hints.use_api_first = use_api_first
    cloned.runner_hints.use_embedded_json_first = use_embedded_json_first
    cloned.runner_hints.use_browser = use_browser
    cloned.runner_hints.store_debug_samples = False

    cloned.config.notes.append(f"Strategy trial prepared: {strategy_name}")
    return strategy_name, cloned


def build_trial_variants(build_result: ScraperBuildResult) -> list[tuple[str, ScraperBuildResult]]:
    config = build_result.config
    notes_blob = " ".join(config.notes or "").lower()

    is_strong_api_case = (
        config.runtime_mode == "api"
        and _has_strong_api_plan(config)
        and (
            "api discovery promoted runtime_mode=api" in notes_blob
            or "api discovery best candidate:" in notes_blob
        )
    )

    if is_strong_api_case:
        return [
            _prepare_trial_variant(
                build_result,
                strategy_name="api_trial",
                runtime_mode="api",
                use_api_first=True,
                use_embedded_json_first=False,
                use_browser=False,
            )
        ]

    variants: list[tuple[str, ScraperBuildResult]] = []

    if _has_strong_api_plan(config):
        variants.append(
            _prepare_trial_variant(
                build_result,
                strategy_name="api_trial",
                runtime_mode="api",
                use_api_first=True,
                use_embedded_json_first=False,
                use_browser=False,
            )
        )

    if config.embedded_data_candidates:
        variants.append(
            _prepare_trial_variant(
                build_result,
                strategy_name="embedded_json_trial",
                runtime_mode="http",
                use_api_first=False,
                use_embedded_json_first=True,
                use_browser=False,
            )
        )

    variants.append(
        _prepare_trial_variant(
            build_result,
            strategy_name="html_trial",
            runtime_mode="http",
            use_api_first=False,
            use_embedded_json_first=False,
            use_browser=False,
        )
    )

    if _is_js_heavy_config(build_result) or build_result.config.runtime_mode in {"browser", "hybrid"}:
        variants.append(
            _prepare_trial_variant(
                build_result,
                strategy_name="browser_trial",
                runtime_mode="browser",
                use_api_first=False,
                use_embedded_json_first=False,
                use_browser=True,
            )
        )

    deduped: list[tuple[str, ScraperBuildResult]] = []
    seen: set[str] = set()

    for name, variant in variants:
        key = (
            f"{name}|{variant.config.runtime_mode}|"
            f"{variant.runner_hints.use_embedded_json_first}|"
            f"{variant.runner_hints.use_api_first}|"
            f"{variant.config.traversal_mode}"
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append((name, variant))

    return deduped