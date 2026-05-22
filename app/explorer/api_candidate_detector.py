from __future__ import annotations

from urllib.parse import urlparse

from app.schemas import TargetProbeResult


def build_api_candidates(probe: TargetProbeResult) -> list[str]:
    if not probe.has_api_hint:
        return []

    base = probe.final_url or probe.url
    parsed = urlparse(base)
    origin = f"{parsed.scheme}://{parsed.netloc}"

    candidates = [
        f"{origin}/api/",
        f"{origin}/api/v1/",
        f"{origin}/graphql",
        f"{origin}/wp-json/",
    ]

    deduped: list[str] = []
    seen = set()
    for item in candidates:
        if item not in seen:
            seen.add(item)
            deduped.append(item)

    return deduped


def build_embedded_data_candidates(probe: TargetProbeResult) -> list[str]:
    candidates: list[str] = []

    if probe.has_api_hint:
        candidates.extend(
            [
                "__NEXT_DATA__",
                "JSON-LD",
                "inline JSON in <script>",
                "XHR/fetch payloads",
            ]
        )

    if probe.is_probably_js_heavy:
        candidates.extend(
            [
                "hydration payload",
                "client-side state container",
            ]
        )

    deduped: list[str] = []
    seen = set()
    for item in candidates:
        if item not in seen:
            seen.add(item)
            deduped.append(item)

    return deduped