import pytest

from app.explorer.api_discovery_contract import ApiDiscoveryCandidate
from app.explorer.api_discovery_engine import (
    _prune_noisy_results,
    discover_api_candidates,
)


@pytest.mark.asyncio
async def test_discover_api_candidates_skips_challenge_bundle_seed() -> None:
    html = """
    <html>
      <head>
        <script src="/__challenge_abc123/challenge.js"></script>
      </head>
      <body>
        <h1>Booking</h1>
      </body>
    </html>
    """

    results = await discover_api_candidates("https://www.booking.com/", html, limit=8)

    assert not any("__challenge" in item.url.lower() for item in results)
    assert not any("challenge.js" in item.url.lower() for item in results)


def test_prune_noisy_results_drops_non_json_js_bundle_with_no_api() -> None:
    results = [
        ApiDiscoveryCandidate(
            url="https://www.booking.com/static/app.js",
            source="js_bundle",
            score=-1.5,
            looks_like_json=False,
            looks_like_records_api=False,
            notes=["js_bundle_probe_found=0", "js_scanned_no_api"],
        )
    ]

    cleaned = _prune_noisy_results(results)

    assert cleaned == []