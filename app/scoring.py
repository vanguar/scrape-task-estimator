from __future__ import annotations

from app.schemas import ComplexityReport, TargetProbeResult


def _level_from_score(score: int) -> str:
    if score <= 18:
        return "easy"
    if score <= 42:
        return "medium"
    if score <= 68:
        return "hard"
    return "expert"


def _requested_fields_imply_detail_pages(desired_fields: list[str]) -> bool:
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
    lowered = {field.lower() for field in desired_fields}
    return any(field in lowered for field in detail_like)


def build_complexity_report(
    probes: list[TargetProbeResult],
    task_text: str,
    desired_fields: list[str],
) -> ComplexityReport:
    score = 0
    reasoning: list[str] = []

    task_lower = task_text.lower()
    detail_pages_likely_required = _requested_fields_imply_detail_pages(desired_fields)

    if len(probes) > 1:
        score += 6
        reasoning.append("Несколько источников данных умеренно увеличивают сложность.")

    if len(desired_fields) >= 8:
        score += 4
        reasoning.append("Большое количество полей увеличивает объём валидации и нормализации.")

    if "login" in task_lower or "авториза" in task_lower or "log in" in task_lower:
        score += 8
        reasoning.append("В ТЗ есть признаки работы через авторизацию.")

    if "app" in task_lower or "application" in task_lower or "приложен" in task_lower:
        score += 20
        reasoning.append("Похоже, что задача может затрагивать приложение, а не обычный сайт.")

    if "database" in task_lower or "sql" in task_lower or "база дан" in task_lower:
        score += 18
        reasoning.append("Работа с базой данных требует отдельной стратегии доступа и экспорта.")

    for probe in probes:
        if probe.error:
            score += 10
            reasoning.append(f"Не удалось нормально прощупать {probe.url}, это повышает неопределённость.")
            continue

        if probe.is_html:
            score += 3
            reasoning.append(f"{probe.url}: сайт отдал HTML и доступен для первичного анализа.")

        if probe.has_listing_hint:
            score += 2
            reasoning.append(f"{probe.url}: страница похожа на листинг или каталог сущностей.")

        if probe.has_detail_page_hint and detail_pages_likely_required:
            score += 5
            reasoning.append(f"{probe.url}: для запрошенных полей, вероятно, придётся ходить по детальным страницам.")
        elif probe.has_detail_page_hint:
            score += 2
            reasoning.append(f"{probe.url}: есть признаки детальных страниц, но они могут быть не обязательны.")

        if probe.has_pagination_hint:
            score += 4
            reasoning.append(f"{probe.url}: обнаружены признаки пагинации.")

        if probe.has_table_hint:
            score += 2
            reasoning.append(f"{probe.url}: есть признаки табличной структуры данных.")

        if probe.is_probably_js_heavy:
            score += 14
            reasoning.append(f"{probe.url}: сайт похож на JS-heavy и может требовать браузерной автоматизации.")

        if probe.has_login_form_hint:
            score += 14
            reasoning.append(f"{probe.url}: найдены признаки реальной формы входа или защищённого доступа.")
        elif probe.has_login_hint:
            score += 4
            reasoning.append(f"{probe.url}: замечены косвенные признаки входа, но без явного login wall.")

        if probe.has_api_hint:
            score += 3
            reasoning.append(f"{probe.url}: есть шанс, что данные доступны через API/XHR.")

        if probe.anti_bot_hint:
            score += 18
            reasoning.append(f"{probe.url}: есть признаки антибот-защиты.")

        if probe.status_code in (403, 429):
            score += 18
            reasoning.append(f"{probe.url}: статус {probe.status_code} указывает на ограничения доступа.")

    score = min(score, 100)
    level = _level_from_score(score)

    if not reasoning:
        reasoning.append("Задача выглядит базовой, без явных признаков высокой сложности.")

    return ComplexityReport(score=score, level=level, reasoning=reasoning)