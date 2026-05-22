from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

from bs4 import BeautifulSoup

from app.schemas_builder import PaginationSelectorPlan


NEXT_TEXT_HINTS = {
    "next",
    "next >",
    ">",
    "older",
    "more",
    "load more",
    "show more",
    "weiter",
    "weiter >",
    "след",
    "следующая",
    "далі",
    "наступна",
}


def _infer_next_from_current_url(current_url: str) -> str | None:
    parsed = urlparse(current_url)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))

    for key in ("page", "p", "paged", "pg"):
        if key in query:
            try:
                current_num = int(query[key])
            except Exception:
                continue
            query[key] = str(current_num + 1)
            return urlunparse(parsed._replace(query=urlencode(query, doseq=True)))

    path = parsed.path or "/"

    match = re.search(r"/page/(\d+)(/)?$", path)
    if match:
        current_num = int(match.group(1))
        new_path = re.sub(r"/page/\d+(/)?$", f"/page/{current_num + 1}", path)
        return urlunparse(parsed._replace(path=new_path))

    match = re.search(r"/p/(\d+)(/)?$", path)
    if match:
        current_num = int(match.group(1))
        new_path = re.sub(r"/p/\d+(/)?$", f"/p/{current_num + 1}", path)
        return urlunparse(parsed._replace(path=new_path))

    return None


def _find_next_by_selector_plan(
    current_url: str,
    soup: BeautifulSoup,
    selector_plan: PaginationSelectorPlan,
) -> str | None:
    mode = selector_plan.mode

    if mode == "next_button":
        for candidate in selector_plan.selectors:
            if candidate.kind != "css":
                continue
            try:
                found = soup.select_one(candidate.value)
            except Exception:
                found = None
            if not found:
                continue

            if candidate.target == "attr" and candidate.attr:
                raw = found.get(candidate.attr)
                if raw:
                    return urljoin(current_url, str(raw).strip())

    if mode == "query_param" and selector_plan.fallback_to_incremental_patterns:
        parsed = urlparse(current_url)
        query = dict(parse_qsl(parsed.query, keep_blank_values=True))

        for candidate in selector_plan.selectors:
            if candidate.kind != "query_param":
                continue
            key = candidate.value
            if key in query:
                try:
                    current_num = int(query[key])
                except Exception:
                    continue
                query[key] = str(current_num + 1)
                return urlunparse(parsed._replace(query=urlencode(query, doseq=True)))

    if mode == "path_segment" and selector_plan.fallback_to_incremental_patterns:
        parsed = urlparse(current_url)
        path = parsed.path or "/"

        for candidate in selector_plan.selectors:
            if candidate.kind != "path_pattern":
                continue
            pattern = candidate.value
            if pattern == "/page/{n}":
                match = re.search(r"/page/(\d+)(/)?$", path)
                if match:
                    current_num = int(match.group(1))
                    new_path = re.sub(r"/page/\d+(/)?$", f"/page/{current_num + 1}", path)
                    return urlunparse(parsed._replace(path=new_path))
            elif pattern == "/p/{n}":
                match = re.search(r"/p/(\d+)(/)?$", path)
                if match:
                    current_num = int(match.group(1))
                    new_path = re.sub(r"/p/\d+(/)?$", f"/p/{current_num + 1}", path)
                    return urlunparse(parsed._replace(path=new_path))

    return None


def find_next_page_url(
    current_url: str,
    html: str,
    pagination_mode: str,
    selector_plan: PaginationSelectorPlan | None = None,
) -> str | None:
    soup = BeautifulSoup(html, "lxml")

    mode = (pagination_mode or "").strip().lower()

    # Даже если builder прислал "none", не выключаем полностью structural detection.
    # Запрещаем только агрессивное deterministic increment.
    hard_disable = mode in {"disabled", "off"}

    # 0) selector plan first
    if selector_plan and not hard_disable:
        by_plan = _find_next_by_selector_plan(current_url, soup, selector_plan)
        if by_plan:
            return by_plan

    # 1) explicit rel / common next button
    next_li = soup.select_one("li.next a[href], a[rel='next'][href], link[rel='next'][href]")
    if next_li:
        href = (next_li.get("href") or "").strip()
        if href:
            return urljoin(current_url, href)

    # 2) generic text/button fallback
    for link in soup.select("a[href], button[data-href]"):
        text = link.get_text(" ", strip=True).lower()
        href = (link.get("href") or link.get("data-href") or "").strip()
        if not href:
            continue

        rel = " ".join(link.get("rel", [])).lower() if link.get("rel") else ""
        classes = " ".join(link.get("class", [])).lower()

        if (
            "next" in rel
            or text in NEXT_TEXT_HINTS
            or "next" in text
            or "pagination-next" in classes
        ):
            return urljoin(current_url, href)

    # 3) numeric paginator fallback
    current_num = None
    for node in soup.select(".pagination .active, .pager .active, .page-item.active, .current"):
        text = node.get_text(" ", strip=True)
        if text.isdigit():
            current_num = int(text)
            break

    if current_num is not None:
        for link in soup.select("a[href]"):
            text = link.get_text(" ", strip=True)
            if text.isdigit() and int(text) == current_num + 1:
                href = (link.get("href") or "").strip()
                if href:
                    return urljoin(current_url, href)

    # 4) deterministic increment by mode
    # Делаем только когда режим действительно поддерживает инкремент.
    if mode in {"query_param", "path_segment"}:
        guessed = _infer_next_from_current_url(current_url)
        if guessed:
            return guessed

    # 5) weak fallback: detect page=N links
    page_links: list[tuple[int, str]] = []
    for link in soup.select("a[href]"):
        href = (link.get("href") or "").strip()
        if not href:
            continue

        abs_url = urljoin(current_url, href)
        parsed = urlparse(abs_url)
        query = dict(parse_qsl(parsed.query, keep_blank_values=True))

        for key in ("page", "p", "paged", "pg"):
            if key in query:
                try:
                    page_num = int(query[key])
                except Exception:
                    continue
                page_links.append((page_num, abs_url))
                break

        match = re.search(r"/page/(\d+)(/)?$", parsed.path or "")
        if match:
            page_links.append((int(match.group(1)), abs_url))

    if page_links:
        page_links.sort(key=lambda item: item[0])

        current_guess = 1
        parsed_current = urlparse(current_url)
        query_current = dict(parse_qsl(parsed_current.query, keep_blank_values=True))

        for key in ("page", "p", "paged", "pg"):
            if key in query_current:
                try:
                    current_guess = int(query_current[key])
                except Exception:
                    pass

        match = re.search(r"/page/(\d+)(/)?$", parsed_current.path or "")
        if match:
            try:
                current_guess = int(match.group(1))
            except Exception:
                pass

        for page_num, abs_url in page_links:
            if page_num > current_guess:
                return abs_url

    return None