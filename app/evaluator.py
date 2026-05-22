from __future__ import annotations

from app.pricing import estimate_effort, estimate_price
from app.probes.http_probe import probe_url
from app.schemas import (
    EvaluateRequest,
    EvaluationReport,
    ExecutionBrief,
    RecommendedStack,
)
from app.scoring import build_complexity_report
from app.task_analyzer import analyze_task_text


def _build_task_summary(request: EvaluateRequest) -> str:
    fields = ", ".join(request.desired_fields) if request.desired_fields else "not specified"
    targets_count = len(request.targets)

    return (
        f"Task received with {targets_count} target(s). "
        f"Requested output format: {request.output_format}. "
        f"Desired fields: {fields}."
    )


def _detail_pages_required(desired_fields: list[str]) -> bool:
    """
    Decide whether the pipeline should prefer listing->detail traversal.

    Important:
    this is NOT only about long-text fields.
    Some fields are commonly absent or weak on listing cards and are much
    more reliably recovered from detail pages in generic job/directory cases.
    """

    detail_like = {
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

    detail_preferred_non_longtext = {
        "date_posted",
        "apply_url",
        "email",
        "contact_email",
        "phone",
        "contact_phone",
        "mobile",
    }

    lowered = {str(field).strip().lower() for field in desired_fields or [] if str(field).strip()}

    if not lowered:
        return False

    return bool(lowered & (detail_like | detail_preferred_non_longtext))


def _build_stack(complexity_level: str, probes, task_type: str) -> RecommendedStack:
    primary = ["python", "httpx", "beautifulsoup4", "lxml"]
    fallback = []
    anti_bot = []

    if any(p.has_api_hint for p in probes):
        fallback.append("api reverse engineering")

    if any(p.is_probably_js_heavy for p in probes):
        primary.append("playwright")

    if task_type == "database_export":
        primary = ["python", "sqlalchemy", "pandas"]
        fallback = ["direct database export", "schema inspection"]

    if task_type == "app_scraping":
        primary = ["python", "playwright", "mitm/network inspection"]
        fallback = ["mobile API discovery", "emulator-based analysis"]

    if task_type == "document_extraction":
        primary = ["python", "pandas", "openpyxl", "pdf parsing"]
        fallback = ["document preprocessing", "schema normalization"]

    if complexity_level in ("hard", "expert"):
        fallback.extend(["session handling", "retry logic", "structured logging"])

    if any(p.anti_bot_hint or p.status_code in (403, 429) for p in probes):
        anti_bot.extend(["rate limiting", "proxy rotation if needed", "header/session tuning"])

    if not fallback:
        fallback = ["http-only scraping strategy"]

    if not anti_bot:
        anti_bot = ["polite throttling"]

    deduped_primary = list(dict.fromkeys(primary))
    deduped_fallback = list(dict.fromkeys(fallback))
    deduped_antibot = list(dict.fromkeys(anti_bot))

    return RecommendedStack(
        primary=deduped_primary,
        fallback=deduped_fallback,
        anti_bot=deduped_antibot,
    )


def _build_mechanics(probes, task_type: str, detail_pages_required: bool) -> list[str]:
    mechanics = ["analyze target structure", "extract entities", "normalize fields", "export results"]

    if task_type == "database_export":
        return [
            "inspect data source access method",
            "identify tables or collections",
            "extract requested fields",
            "normalize schema",
            "export results",
        ]

    if task_type == "document_extraction":
        return [
            "inspect document structure",
            "extract target fields",
            "normalize rows and columns",
            "validate parsed values",
            "export results",
        ]

    if any(p.has_pagination_hint for p in probes):
        mechanics.insert(1, "handle pagination")

    if detail_pages_required and any(p.has_detail_page_hint for p in probes):
        mechanics.insert(2, "follow detail pages")

    if any(p.is_probably_js_heavy for p in probes):
        mechanics.insert(1, "render dynamic content via browser automation")

    if any(p.has_api_hint for p in probes):
        mechanics.insert(1, "inspect background API/XHR requests")

    return mechanics


def _build_risks(probes, complexity_level: str, brief_risks: list[str], task_analysis) -> list[str]:
    risks: list[str] = list(brief_risks)

    if any(p.error for p in probes):
        risks.append("Some targets could not be probed reliably during initial analysis.")

    if any(p.is_probably_js_heavy for p in probes):
        risks.append("Dynamic rendering may require browser automation and increase runtime.")

    if any(p.has_login_form_hint for p in probes):
        risks.append("Protected areas may require credentials, session handling, or authenticated scraping.")

    if any(p.anti_bot_hint or p.status_code in (403, 429) for p in probes):
        risks.append("Anti-bot or access controls may affect stability and cost.")

    if len(probes) > 1:
        risks.append("Multiple targets may require per-source selectors and separate normalization rules.")

    if any(sig in task_analysis.scope_signals for sig in ["contact_email_field", "contact_phone_field"]):
        risks.append("Contact fields may require validation, cleanup, and deduplication.")

    if len(task_analysis.questions_for_client) >= 4:
        risks.append("Scope still has unresolved details that should be clarified before fixed-price commitment.")

    if complexity_level in ("hard", "expert"):
        risks.append("This task may require iterative debugging and selector maintenance.")

    deduped = []
    seen = set()
    for risk in risks:
        if risk not in seen:
            seen.add(risk)
            deduped.append(risk)

    if not deduped:
        deduped.append("No major blockers detected at probe stage.")

    return deduped


def _build_execution_brief(
    request: EvaluateRequest,
    probes,
    complexity_level: str,
    task_type: str,
    detail_pages_required: bool,
) -> ExecutionBrief:
    if task_type == "database_export":
        strategy = "direct_data_access_first"
    elif task_type == "document_extraction":
        strategy = "document_parse_first"
    elif any(p.is_probably_js_heavy for p in probes):
        strategy = "playwright_first_then_probe_api"
    elif any(p.has_api_hint for p in probes):
        strategy = "probe_api_first_then_fallback_to_html"
    else:
        strategy = "http_parse_first"

    validation_rules = [
        "deduplicate by canonical url or primary key",
        "reject rows where all requested fields are empty",
    ]

    for field in request.desired_fields:
        lowered = field.lower()
        if "email" in lowered:
            validation_rules.append("email must match regex-like structure")
        if "price" in lowered:
            validation_rules.append("price must be normalized to numeric/string currency format")
        if "url" in lowered or "link" in lowered or "website" in lowered:
            validation_rules.append("links must be absolute or resolvable")
        if "phone" in lowered:
            validation_rules.append("phone numbers should be normalized consistently")

    if complexity_level in ("hard", "expert"):
        validation_rules.append("store raw source snippet for debugging difficult records")

    deduped_rules = []
    seen = set()
    for rule in validation_rules:
        if rule not in seen:
            seen.add(rule)
            deduped_rules.append(rule)

    return ExecutionBrief(
        preferred_strategy=strategy,
        output_format=request.output_format or "csv",
        validation_rules=deduped_rules,
        detail_pages_required=detail_pages_required,
    )


def _build_human_summary(
    report_level: str,
    effort_min: int,
    effort_max: int,
    probes,
    bid_recommendation: str,
    task_type: str,
    detail_pages_required: bool,
) -> str:
    if report_level == "easy":
        opener = "Задача выглядит относительно простой."
    elif report_level == "medium":
        opener = "Задача выглядит умеренно сложной."
    elif report_level == "hard":
        opener = "Задача выглядит сложной."
    else:
        opener = "Задача выглядит очень сложной и рискованной."

    task_type_map = {
        "generic_web_scraping": "Обычный web scraping.",
        "directory_extraction": "Похоже на extraction из каталога или directory.",
        "ecommerce_scraping": "Похоже на e-commerce scraping.",
        "lead_generation": "Похоже на lead generation / контактный сбор.",
        "job_data_extraction": "Похоже на выгрузку вакансий или job data.",
        "database_export": "Похоже на задачу ближе к database export, чем к scraping.",
        "app_scraping": "Похоже на scraping/analysis приложения.",
        "document_extraction": "Похоже на extraction из документов или файлов.",
        "unknown": "Тип задачи пока не определён уверенно.",
    }

    bid_map = {
        "good_fit": "Эту задачу можно брать без особых опасений.",
        "good_fit_with_questions": "Задачу можно брать, но сначала лучше уточнить scope.",
        "caution": "По задаче есть неопределённость, лучше быть осторожным.",
        "avoid_fixed_price": "Лучше не обещать жёсткий fixed price без уточнений.",
        "high_risk": "Задача выглядит рискованной для оценки и исполнения.",
    }

    notes = []

    if any(p.has_pagination_hint for p in probes):
        notes.append("Есть пагинация")

    if detail_pages_required and any(p.has_detail_page_hint for p in probes):
        notes.append("скорее всего нужны детальные страницы")

    if any(p.is_probably_js_heavy for p in probes):
        notes.append("возможна browser automation")

    if any(p.status_code in (403, 429) or p.anti_bot_hint for p in probes):
        notes.append("есть риск ограничений доступа")

    tail = ". ".join(notes)
    if tail:
        tail = f" {tail}."

    return (
        f"{opener} {task_type_map.get(task_type, '')} "
        f"Оценка по времени: примерно {effort_min}–{effort_max} ч. "
        f"{bid_map.get(bid_recommendation, '')}{tail}"
    )


def _build_markdown_report(
    request: EvaluateRequest,
    task_analysis,
    complexity,
    effort,
    price,
    stack,
    mechanics,
    risks,
    execution_brief,
    human_summary: str,
) -> str:
    targets_md = "\n".join([f"- {str(target)}" for target in request.targets]) or "- not provided"
    fields_md = "\n".join([f"- {field}" for field in request.desired_fields]) or "- not provided"
    questions_md = "\n".join([f"- {q}" for q in task_analysis.questions_for_client]) or "- none"
    scope_md = "\n".join([f"- {s}" for s in task_analysis.scope_signals]) or "- none"
    reasoning_md = "\n".join([f"- {r}" for r in complexity.reasoning]) or "- none"
    stack_primary_md = "\n".join([f"- {x}" for x in stack.primary]) or "- none"
    stack_fallback_md = "\n".join([f"- {x}" for x in stack.fallback]) or "- none"
    stack_antibot_md = "\n".join([f"- {x}" for x in stack.anti_bot]) or "- none"
    mechanics_md = "\n".join([f"- {x}" for x in mechanics]) or "- none"
    risks_md = "\n".join([f"- {x}" for x in risks]) or "- none"
    validation_md = "\n".join([f"- {x}" for x in execution_brief.validation_rules]) or "- none"

    return f"""# Scrape Task Evaluation Report

## Summary
{human_summary}

## Client Brief
{request.task_text}

## Targets
{targets_md}

## Desired Fields
{fields_md}

## Task Analysis
- task_type: {task_analysis.task_type}
- bid_recommendation: {task_analysis.bid_recommendation}

### Scope Signals
{scope_md}

### Questions For Client
{questions_md}

## Complexity
- score: {complexity.score}
- level: {complexity.level}

### Reasoning
{reasoning_md}

## Effort Estimate
- hours_min: {effort.hours_min}
- hours_max: {effort.hours_max}
- confidence: {effort.confidence}

## Price Estimate
- currency: {price.currency}
- fixed_price_min: {price.fixed_price_min}
- fixed_price_max: {price.fixed_price_max}
- hourly_equivalent_min: {price.hourly_equivalent_min}
- hourly_equivalent_max: {price.hourly_equivalent_max}

## Recommended Stack
### Primary
{stack_primary_md}

### Fallback
{stack_fallback_md}

### Anti-bot / Access
{stack_antibot_md}

## Mechanics
{mechanics_md}

## Risks
{risks_md}

## Execution Brief For Agent 2
- preferred_strategy: {execution_brief.preferred_strategy}
- output_format: {execution_brief.output_format}
- detail_pages_required: {str(execution_brief.detail_pages_required).lower()}

### Validation Rules
{validation_md}
""".strip()


async def evaluate_task(request: EvaluateRequest) -> EvaluationReport:
    probes = []
    for target in request.targets:
        probe = await probe_url(str(target))
        probes.append(probe)

    task_analysis = analyze_task_text(
        task_text=request.task_text,
        desired_fields=request.desired_fields,
        target_count=len(request.targets),
    )

    if request.task_config and request.task_config.task_type:
        task_analysis = task_analysis.model_copy(
            update={"task_type": request.task_config.task_type}
        )

    complexity = build_complexity_report(
        probes=probes,
        task_text=request.task_text,
        desired_fields=request.desired_fields,
    )

    effort = estimate_effort(
        level=complexity.level,
        target_count=len(request.targets),
        field_count=len(request.desired_fields),
        scope_signals=task_analysis.scope_signals,
    )

    price = estimate_price(
        level=complexity.level,
        effort=effort,
        bid_recommendation=task_analysis.bid_recommendation,
    )

    detail_pages_required = _detail_pages_required(request.desired_fields)

    stack = _build_stack(complexity.level, probes, task_analysis.task_type)
    mechanics = _build_mechanics(probes, task_analysis.task_type, detail_pages_required)
    risks = _build_risks(probes, complexity.level, task_analysis.task_risks_from_brief, task_analysis)
    execution_brief = _build_execution_brief(
        request,
        probes,
        complexity.level,
        task_analysis.task_type,
        detail_pages_required,
    )
    human_summary = _build_human_summary(
        complexity.level,
        effort.hours_min,
        effort.hours_max,
        probes,
        task_analysis.bid_recommendation,
        task_analysis.task_type,
        detail_pages_required,
    )
    markdown_report = _build_markdown_report(
        request=request,
        task_analysis=task_analysis,
        complexity=complexity,
        effort=effort,
        price=price,
        stack=stack,
        mechanics=mechanics,
        risks=risks,
        execution_brief=execution_brief,
        human_summary=human_summary,
    )

    return EvaluationReport(
        task_summary=_build_task_summary(request),
        task_text=request.task_text,
        task_analysis=task_analysis,
        targets=probes,
        complexity=complexity,
        recommended_stack=stack,
        mechanics=mechanics,
        effort_estimate=effort,
        price_estimate=price,
        risks=risks,
        execution_brief_for_agent_2=execution_brief,
        human_summary=human_summary,
        markdown_report=markdown_report,
        desired_fields=request.desired_fields,
        run_scope=request.run_scope,
        task_config=request.task_config,
    )