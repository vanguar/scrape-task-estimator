from __future__ import annotations

from app.schemas_explorer import SiteTargetExploration


LISTING_CONTAINER_CANDIDATES = [
    "article",
    ".product",
    ".product-item",
    ".card",
    ".listing",
    ".result",
    "li article",
    "div[class*=item]",
    "div[class*=card]",
]

TITLE_SELECTORS = [
    "h1",
    "h2",
    "h3",
    ".title",
    ".name",
    ".product-title",
    "a[title]",
]

URL_SELECTORS = [
    "a[href]",
    "h2 a",
    "h3 a",
    ".card a",
]

PRICE_SELECTORS = [
    ".price",
    ".price_color",
    "[class*=price]",
    "[data-price]",
]

DESCRIPTION_SELECTORS = [
    "[itemprop=description]",
    ".description",
    ".product-description",
    "article p",
    "main p",
]


def build_listing_selector_plan(target: SiteTargetExploration) -> dict:
    return {
        "containers": LISTING_CONTAINER_CANDIDATES,
        "title": TITLE_SELECTORS,
        "url": URL_SELECTORS,
        "price": PRICE_SELECTORS,
    }


def build_detail_selector_plan(target: SiteTargetExploration) -> dict:
    return {
        "description": DESCRIPTION_SELECTORS
    }


def build_pagination_selectors(target: SiteTargetExploration) -> list[str]:
    if target.pagination_type == "next_button":
        return [
            "li.next a",
            "a[rel=next]",
            ".pagination a",
        ]

    if target.pagination_type == "query_param":
        return ["?page=", "&page=", "&p="]

    return []


def build_selector_config(target: SiteTargetExploration) -> dict:
    return {
        "listing": build_listing_selector_plan(target),
        "detail": build_detail_selector_plan(target),
        "pagination": build_pagination_selectors(target),
    }