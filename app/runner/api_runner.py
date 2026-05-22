from __future__ import annotations

from urllib.parse import urlparse

from app.runner.http_client import RunnerHttpClient
from app.runner_contract import RawRecord, RunnerExecutionStats, RunnerResult
from app.schemas_builder import ApiExtractionPlan, ScraperBuildResult
from app.config import settings


NAME_KEYS = ["title", "name", "headline", "product_name", "company_name", "firstName", "lastName"]
URL_KEYS = ["url", "link", "source_url", "website", "@id"]
PRICE_KEYS = ["price", "amount", "cost"]
DESCRIPTION_KEYS = ["description", "content", "body", "text", "details", "articleBody"]
EMAIL_KEYS = ["email", "contact_email"]
PHONE_KEYS = ["phone", "contact_phone", "mobile", "telephone"]
LOCATION_KEYS = [
    "location",
    "city",
    "address",
    "address.city",
    "address.address",
    "address.state",
    "company.address.city",
]
CATEGORY_KEYS = ["category", "type", "industry", "@type", "company.department"]


def _get_by_path(obj, path: str | None):
    if not path:
        return obj

    current = obj
    for part in path.split("."):
        if isinstance(current, dict):
            current = current.get(part)
        else:
            return None
    return current


def _normalize_simple_value(value):
    if value is None:
        return None

    if isinstance(value, (str, int, float, bool)):
        text = str(value).strip()
        return text or None

    if isinstance(value, list):
        compact = [str(v).strip() for v in value if str(v).strip()]
        return ", ".join(compact) if compact else None

    if isinstance(value, dict):
        for key in ("url", "name", "title", "value", "label", "text"):
            candidate = value.get(key)
            if candidate is not None:
                text = str(candidate).strip()
                if text:
                    return text
        return None

    text = str(value).strip()
    return text or None

def _infer_records_path_from_payload(payload, max_depth: int = 2) -> str | None:
    preferred_keys = (
        "results",
        "data",
        "items",
        "products",
        "users",
        "records",
        "list",
        "entries",
        "rows",
        "hits",
    )

    def walk(obj, prefix: str = "", depth: int = 0) -> str | None:
        if depth > max_depth:
            return None

        if isinstance(obj, dict):
            keys = list(obj.keys())
            ordered_keys = [k for k in preferred_keys if k in obj] + [k for k in keys if k not in preferred_keys]

            for key in ordered_keys:
                value = obj.get(key)
                path = f"{prefix}.{key}" if prefix else key

                if isinstance(value, list):
                    sample = [item for item in value[:3] if isinstance(item, dict)]
                    if sample:
                        return path

                if isinstance(value, dict):
                    nested = walk(value, prefix=path, depth=depth + 1)
                    if nested:
                        return nested

        return None

    return walk(payload)

def _extract_records_from_payload(payload, records_path: str | None) -> list[dict]:
    effective_path = records_path or _infer_records_path_from_payload(payload)
    target = _get_by_path(payload, effective_path)

    if isinstance(target, list):
        return [item for item in target if isinstance(item, dict)]

    if isinstance(target, dict):
        for key in ("results", "data", "items", "products", "users", "records", "list", "entries", "rows", "hits"):
            value = target.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]

    if effective_path is None:
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]

        if isinstance(payload, dict):
            for key in ("results", "data", "items", "products", "users", "records", "list", "entries", "rows", "hits"):
                value = payload.get(key)
                if isinstance(value, list):
                    return [item for item in value if isinstance(item, dict)]

    return []


def _infer_aliases(field_name: str) -> list[str]:
    lowered = field_name.lower()

    if lowered in {"name", "title", "product_name", "company_name"}:
        return NAME_KEYS
    if lowered in {"url", "link", "source_url", "website"}:
        return URL_KEYS
    if lowered in {"price", "amount", "cost"}:
        return PRICE_KEYS
    if lowered in {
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
    }:
        return DESCRIPTION_KEYS
    if lowered in {"email", "contact_email"}:
        return EMAIL_KEYS
    if lowered in {"phone", "contact_phone", "mobile"}:
        return PHONE_KEYS
    if lowered in {"location", "city", "address"}:
        return LOCATION_KEYS
    if lowered in {"category", "type", "industry"}:
        return CATEGORY_KEYS

    return [lowered, field_name]

def _compose_person_name(record_obj: dict, field_name: str) -> str | None:
    lowered = field_name.lower()
    if lowered not in {"name", "title", "full_name"}:
        return None

    first_name = _normalize_simple_value(
        record_obj.get("firstName") or record_obj.get("first_name")
    )
    last_name = _normalize_simple_value(
        record_obj.get("lastName") or record_obj.get("last_name")
    )

    full_name = " ".join(part for part in [first_name, last_name] if part)
    return full_name or None


def _synthesize_collection_item_url(
    record_obj: dict,
    field_name: str,
    endpoint_url: str | None,
) -> str | None:
    lowered = field_name.lower()
    if lowered not in {"url", "link", "source_url", "website"}:
        return None

    if not endpoint_url:
        return None

    record_id = record_obj.get("id")
    if record_id is None:
        return None

    base = str(endpoint_url).split("?", 1)[0].rstrip("/")
    lowered_base = base.lower()

    if lowered_base.endswith((".json", "/graphql")):
        return None

    if "/api/" in lowered_base:
        return None

    return f"{base}/{record_id}"


def _pick_field_value(
    record_obj: dict,
    source_key: str,
    field_name: str,
    endpoint_url: str | None = None,
):
    composite_name = _compose_person_name(record_obj, field_name)
    if composite_name:
        return composite_name

    direct = _get_by_path(record_obj, source_key)
    value = _normalize_simple_value(direct)
    if value is not None:
        return value

    for alias in _infer_aliases(field_name):
        candidate = _get_by_path(record_obj, alias)
        value = _normalize_simple_value(candidate)
        if value is not None:
            return value

    synthesized_url = _synthesize_collection_item_url(record_obj, field_name, endpoint_url)
    if synthesized_url is not None:
        return synthesized_url

    return None

def _record_signature(mapped_record: dict) -> str:
    parts = []
    for key in sorted(mapped_record.keys()):
        parts.append(f"{key}={str(mapped_record.get(key) or '').strip().lower()}")
    return "|".join(parts)


class ApiRunner:
    async def run(self, build_result: ScraperBuildResult) -> RunnerResult:
        config = build_result.config
        hints = build_result.runner_hints
        plan: ApiExtractionPlan | None = config.api_extraction_plan

        stats = RunnerExecutionStats()
        warnings: list[str] = []
        errors: list[str] = []
        raw_records: list[RawRecord] = []
        visited_urls: list[str] = []

        if plan is None:
            return RunnerResult(
                status="error",
                config=config,
                hints=hints,
                raw_records=[],
                stats=stats,
                warnings=["API runtime selected, but api_extraction_plan is missing."],
                errors=[],
                visited_urls=[],
            )

        warnings.append(
            f"API runner starting with endpoint={plan.endpoint_url}, pagination_mode={plan.pagination_mode}."
        )

        seen_signatures: set[str] = set()
        max_pages = min(
            max(1, hints.max_pages_soft_limit),
            settings.runtime_budget_max_api_pages,
        )
        max_output_records = settings.runtime_budget_max_output_records

        async with RunnerHttpClient(polite_delay_ms=hints.polite_delay_ms) as client:
            page = plan.page_start
            offset = 0

            for _ in range(max_pages):
                if stats.records_extracted >= max_output_records:
                    warnings.append(
                        f"Stopped API extraction after reaching max_output_records={max_output_records}."
                    )
                    break

                params = {}

                if plan.pagination_mode == "page_param" and plan.page_param:
                    params[plan.page_param] = page
                    if plan.limit_param and plan.page_size:
                        params[plan.limit_param] = plan.page_size

                elif plan.pagination_mode == "offset_limit":
                    if plan.offset_param:
                        params[plan.offset_param] = offset
                    if plan.limit_param and plan.page_size:
                        params[plan.limit_param] = plan.page_size

                try:
                    status_code, final_url, payload = await client.fetch_json(
                        plan.endpoint_url,
                        params=params or None,
                        retries=2,
                        retry_delay_seconds=1.0,
                    )
                except Exception as exc:
                    errors.append(
                        f"Failed to fetch API endpoint {plan.endpoint_url}: "
                        f"{type(exc).__name__}: {repr(exc)}"
                    )
                    stats.errors_count += 1
                    break

                visited_urls.append(final_url)
                stats.pages_fetched += 1
                stats.api_pages_processed += 1

                if status_code is None or status_code >= 400:
                    errors.append(f"API endpoint returned status {status_code} for {final_url}")
                    stats.errors_count += 1
                    break

                records = _extract_records_from_payload(payload, plan.records_path)
                if not records:
                    warnings.append(f"API pagination finished at {final_url}")
                    break

                page_new_records = 0

                for item in records:
                    if stats.records_extracted >= max_output_records:
                        break

                    mapped: dict = {}

                    for field_map in plan.field_maps:
                        mapped[field_map.field_name] = _pick_field_value(
                            record_obj=item,
                            source_key=field_map.source_key,
                            field_name=field_map.field_name,
                            endpoint_url=plan.endpoint_url,
                        )

                    signature = _record_signature(mapped)
                    if signature in seen_signatures:
                        continue
                    seen_signatures.add(signature)

                    source_url = mapped.get("url") or final_url
                    detail_url = mapped.get("url")

                    raw_records.append(
                        RawRecord(
                            data=mapped,
                            source_url=source_url,
                            detail_url=detail_url,
                        )
                    )
                    stats.records_extracted += 1
                    stats.api_records_mapped_count += 1
                    page_new_records += 1

                if page_new_records > 0:
                    stats.api_used_count += 1
                else:
                    warnings.append(f"API mapping produced 0 new records at {final_url}")
                    break
                if stats.records_extracted >= max_output_records:
                    warnings.append(
                        f"Stopped API extraction after reaching max_output_records={max_output_records}."
                    )
                    break

                if plan.pagination_mode == "none":
                    break

                if plan.pagination_mode == "page_param":
                    page += 1
                    stats.pagination_next_count += 1

                elif plan.pagination_mode == "offset_limit":
                    if not plan.page_size:
                        warnings.append("API offset_limit pagination stopped because page_size is missing.")
                        break
                    offset += plan.page_size
                    stats.pagination_next_count += 1

        status = "ok"
        if errors and raw_records:
            status = "partial"
        elif errors and not raw_records:
            status = "error"

        if raw_records and config.target_domains:
            domain = config.target_domains[0]
        else:
            domain = urlparse(plan.endpoint_url).netloc

        if raw_records:
            warnings.append(f"API mode extracted {len(raw_records)} record(s) from {domain}.")

        return RunnerResult(
            status=status,
            config=config,
            hints=hints,
            raw_records=raw_records,
            stats=stats,
            warnings=list(dict.fromkeys(warnings)),
            errors=list(dict.fromkeys(errors)),
            visited_urls=visited_urls,
        )