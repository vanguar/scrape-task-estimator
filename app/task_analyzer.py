from __future__ import annotations

import re

from app.schemas import TaskAnalysis


def _contains_phrase(text: str, phrases: list[str]) -> bool:
    lowered = text.lower()
    return any(phrase in lowered for phrase in phrases)


def _contains_regex(text: str, patterns: list[str]) -> bool:
    lowered = text.lower()
    return any(re.search(pattern, lowered) for pattern in patterns)


def analyze_task_text(task_text: str, desired_fields: list[str], target_count: int) -> TaskAnalysis:
    text = task_text.lower()
    fields_lower = [field.lower() for field in desired_fields]

    scope_signals: list[str] = []
    questions_for_client: list[str] = []
    task_risks_from_brief: list[str] = []

    if any(word in text for word in ["shop", "store", "product", "sku", "price", "ecommerce", "e-commerce"]):
        task_type = "ecommerce_scraping"
    elif any(word in text for word in ["directory", "listing", "companies", "businesses", "catalog"]):
        task_type = "directory_extraction"
    elif any(word in text for word in ["lead", "email", "phone", "contact", "linkedin"]):
        task_type = "lead_generation"
    elif any(word in text for word in ["job", "vacancy", "career", "hiring"]):
        task_type = "job_data_extraction"
    elif any(word in text for word in ["database", "sql", "postgres", "mysql", "mongodb"]):
        task_type = "database_export"
    elif any(word in text for word in ["app", "android", "ios", "mobile app"]):
        task_type = "app_scraping"
    elif any(word in text for word in ["pdf", "excel", "xlsx", "csv", "document", "invoice"]):
        task_type = "document_extraction"
    elif any(word in text for word in ["scrape", "extract", "crawl", "parse"]):
        task_type = "generic_web_scraping"
    else:
        task_type = "unknown"

    if target_count > 1:
        scope_signals.append("multiple_targets")
        task_risks_from_brief.append("Multiple sources may have different schemas and require source-specific parsing rules.")

    if len(desired_fields) >= 8:
        scope_signals.append("many_output_fields")
        task_risks_from_brief.append("A larger field set increases normalization and QA work.")

    if _contains_phrase(text, ["login", "log in", "sign in", "account", "dashboard", "member area"]):
        scope_signals.append("auth_related_scope")
        task_risks_from_brief.append("Task brief suggests authenticated or gated access.")

    if _contains_phrase(text, ["captcha", "cloudflare", "anti bot", "anti-bot", "blocked", "proxy"]):
        scope_signals.append("anti_bot_related_scope")
        task_risks_from_brief.append("Task brief explicitly hints at anti-bot or blocking risk.")

    if _contains_phrase(text, ["api", "graphql", "xhr", "json endpoint"]):
        scope_signals.append("api_related_scope")

    if _contains_phrase(text, ["app", "android", "ios", "apk", "play store"]):
        scope_signals.append("app_related_scope")
        task_risks_from_brief.append("App scraping usually requires a different workflow than site scraping.")

    if _contains_phrase(text, ["database", "sql", "dump", "export"]):
        scope_signals.append("database_related_scope")

    ongoing_patterns = [
        r"\bweekly\b",
        r"\bdaily\b",
        r"\bmonthly\b",
        r"\brecurring\b",
        r"\bongoing\b",
        r"\bevery day\b",
        r"\bevery week\b",
        r"\bcontinuous\b",
        r"\bregular updates?\b",
        r"\bweekly updates?\b",
        r"\bmonitor(?:ing)?\b",
        r"\btracking\b",
        r"\bscheduled\b",
    ]
    if _contains_regex(text, ongoing_patterns):
        scope_signals.append("ongoing_work_scope")
        task_risks_from_brief.append("This may be an ongoing support task, not a one-time scrape.")

    large_volume_patterns = [
        r"\b10,?000\b",
        r"\b50,?000\b",
        r"\b100,?000\b",
        r"\bmillion[s]?\b",
        r"\blarge scale\b",
        r"\bhuge\b",
        r"\bthousands\b",
    ]
    if _contains_regex(text, large_volume_patterns):
        scope_signals.append("large_volume_scope")
        task_risks_from_brief.append("Large volume may significantly affect runtime, retries, and delivery format.")

    if _contains_phrase(text, ["image", "images", "photo", "photos", "ocr"]):
        scope_signals.append("image_related_scope")
        task_risks_from_brief.append("Image extraction or OCR increases complexity.")

    if _contains_phrase(text, ["pdf", "excel", "xlsx", "csv", "document"]):
        scope_signals.append("document_related_scope")

    if any("email" in field for field in fields_lower):
        scope_signals.append("contact_email_field")
        questions_for_client.append("Do you need validated emails only, or just whatever is publicly visible?")
        task_risks_from_brief.append("Email extraction often needs validation and deduplication.")

    if any("phone" in field for field in fields_lower):
        scope_signals.append("contact_phone_field")
        questions_for_client.append("Should phone numbers be normalized into one standard format?")
        task_risks_from_brief.append("Phone numbers may require country-aware normalization.")

    if any("price" in field for field in fields_lower):
        scope_signals.append("pricing_field")
        questions_for_client.append("Do you need currency normalization and discount parsing, or only raw displayed price?")
        task_risks_from_brief.append("Price fields may require currency parsing and consistent formatting.")

    if any(field in fields_lower for field in ["description", "content", "body", "text"]):
        scope_signals.append("long_text_field")
        questions_for_client.append("Should long text be returned as raw HTML, cleaned text, or summarized text?")
        task_risks_from_brief.append("Long text fields can require cleanup and encoding normalization.")

    if any(field in fields_lower for field in ["url", "link", "source_url", "website"]):
        scope_signals.append("url_field")

    if any(field in fields_lower for field in ["company_name", "company", "name", "city", "country"]):
        task_risks_from_brief.append("Business directory fields may require schema mapping across sources.")

    if not desired_fields:
        questions_for_client.append("What exact fields must be extracted for each record?")
        task_risks_from_brief.append("Output schema is not fully defined.")

    questions_for_client.append("What is the expected number of rows or records?")
    questions_for_client.append("Do you need a one-time export or ongoing updates?")
    questions_for_client.append("What output format do you want: CSV, Excel, JSON, or Google Sheets?")

    if target_count == 0:
        questions_for_client.append("Please provide the target URL or list of target URLs.")

    high_risk_markers = {
        "anti_bot_related_scope",
        "app_related_scope",
    }
    caution_markers = {
        "auth_related_scope",
        "multiple_targets",
        "large_volume_scope",
        "ongoing_work_scope",
        "image_related_scope",
    }

    if any(marker in scope_signals for marker in high_risk_markers):
        bid_recommendation = "high_risk"
    elif any(marker in scope_signals for marker in caution_markers):
        bid_recommendation = "avoid_fixed_price"
    elif len(questions_for_client) >= 5:
        bid_recommendation = "good_fit_with_questions"
    elif task_type == "unknown":
        bid_recommendation = "caution"
    else:
        bid_recommendation = "good_fit"

    deduped_scope = []
    seen_scope = set()
    for item in scope_signals:
        if item not in seen_scope:
            seen_scope.add(item)
            deduped_scope.append(item)

    deduped_questions = []
    seen_questions = set()
    for item in questions_for_client:
        if item not in seen_questions:
            seen_questions.add(item)
            deduped_questions.append(item)

    deduped_risks = []
    seen_risks = set()
    for item in task_risks_from_brief:
        if item not in seen_risks:
            seen_risks.add(item)
            deduped_risks.append(item)

    return TaskAnalysis(
        task_type=task_type,
        scope_signals=deduped_scope,
        questions_for_client=deduped_questions,
        bid_recommendation=bid_recommendation,
        task_risks_from_brief=deduped_risks,
    )