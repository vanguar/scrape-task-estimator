from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlparse


@dataclass(frozen=True)
class HardDomainProfile:
    domain_pattern: str
    why: str
    recommended: str
    blocker_types: tuple[str, ...] = ("anti_bot_detected", "js_rendering_required")
    extraction_mode: str = "browser_first"
    path_prefix: str = ""
    needs_proxy: bool = True
    has_official_api: bool = False
    official_api_name: str = ""

    def matches(self, domain: str, path: str) -> bool:
        domain_lower = domain.lower()
        if domain_lower.startswith("www."):
            domain_lower = domain_lower[4:]

        pattern = self.domain_pattern.lower()

        if pattern.endswith("."):
            base = pattern[:-1]
            domain_ok = domain_lower == base or domain_lower.startswith(base + ".")
        else:
            domain_ok = domain_lower == pattern or domain_lower.endswith("." + pattern)

        if not domain_ok:
            return False

        if self.path_prefix:
            return path.lower().startswith(self.path_prefix.lower())

        return True


HARD_DOMAINS: list[HardDomainProfile] = [
    HardDomainProfile(
        domain_pattern="amazon.",
        blocker_types=("known_antibot_domain", "anti_bot_detected", "js_rendering_required"),
        extraction_mode="browser_first",
        why=(
            "Amazon uses aggressive bot detection: encrypted tokens, fingerprinting, "
            "session cookies, and CAPTCHA challenges. Plain HTTP requests always return "
            "empty results or a robot-check page."
        ),
        recommended="browser runtime + proxy rotation, or Amazon Product Advertising API",
        has_official_api=True,
        official_api_name="Amazon Product Advertising API",
    ),
    HardDomainProfile(
        domain_pattern="linkedin.com",
        blocker_types=("known_antibot_domain", "anti_bot_detected", "login_required"),
        extraction_mode="manual_review_needed",
        why=(
            "LinkedIn blocks all unauthenticated scraping. Login is required for most "
            "content, and automation is detected and banned aggressively."
        ),
        recommended="LinkedIn API (requires partner agreement), or authorized data export",
        needs_proxy=False,
        has_official_api=True,
        official_api_name="LinkedIn API",
    ),
    HardDomainProfile(
        domain_pattern="google.com",
        path_prefix="/search",
        blocker_types=("known_antibot_domain", "anti_bot_detected"),
        extraction_mode="manual_review_needed",
        why=(
            "Google CAPTCHA blocks automated search queries. "
            "High request frequency triggers immediate blocking."
        ),
        recommended="Google Custom Search JSON API or SerpAPI",
        has_official_api=True,
        official_api_name="Google Custom Search API",
    ),
    HardDomainProfile(
        domain_pattern="instagram.com",
        blocker_types=("known_antibot_domain", "anti_bot_detected", "login_required", "js_rendering_required"),
        extraction_mode="manual_review_needed",
        why=(
            "Instagram requires login for all content access and uses extremely "
            "aggressive bot detection. Public pages are also heavily rate-limited."
        ),
        recommended="Instagram Graph API (requires Meta app approval)",
        has_official_api=True,
        official_api_name="Instagram Graph API",
    ),
    HardDomainProfile(
        domain_pattern="facebook.com",
        blocker_types=("known_antibot_domain", "anti_bot_detected", "login_required"),
        extraction_mode="manual_review_needed",
        why=(
            "Facebook blocks all unauthenticated access and enforces strict "
            "login requirements for almost all content."
        ),
        recommended="Facebook Graph API",
        has_official_api=True,
        official_api_name="Facebook Graph API",
    ),
    HardDomainProfile(
        domain_pattern="twitter.com",
        blocker_types=("known_antibot_domain", "anti_bot_detected", "login_required"),
        extraction_mode="manual_review_needed",
        why="Twitter/X requires login for feed access and blocks unauthenticated bots.",
        recommended="Twitter/X API v2",
        has_official_api=True,
        official_api_name="Twitter/X API v2",
    ),
    HardDomainProfile(
        domain_pattern="x.com",
        blocker_types=("known_antibot_domain", "anti_bot_detected", "login_required"),
        extraction_mode="manual_review_needed",
        why="Twitter/X requires login for feed access and blocks unauthenticated bots.",
        recommended="Twitter/X API v2",
        has_official_api=True,
        official_api_name="Twitter/X API v2",
    ),
    HardDomainProfile(
        domain_pattern="tiktok.com",
        blocker_types=("known_antibot_domain", "anti_bot_detected", "js_rendering_required"),
        extraction_mode="manual_review_needed",
        why=(
            "TikTok uses heavy JS rendering, encrypted API calls, "
            "and device fingerprinting to block automated access."
        ),
        recommended="TikTok Research API (restricted access, application required)",
        has_official_api=True,
        official_api_name="TikTok Research API",
    ),
    HardDomainProfile(
        domain_pattern="airbnb.com",
        blocker_types=("known_antibot_domain", "anti_bot_detected", "js_rendering_required"),
        extraction_mode="browser_first",
        why="Airbnb uses JS rendering, rate limiting, and bot fingerprinting. HTTP returns empty pages.",
        recommended="browser runtime + proxy rotation",
    ),
    HardDomainProfile(
        domain_pattern="booking.com",
        blocker_types=("known_antibot_domain", "anti_bot_detected", "js_rendering_required"),
        extraction_mode="browser_first",
        why="Booking.com uses heavy JS rendering and bot detection on search results.",
        recommended="browser runtime + proxy rotation, or Booking.com Affiliate API",
        has_official_api=True,
        official_api_name="Booking.com Affiliate API",
    ),
    HardDomainProfile(
        domain_pattern="indeed.com",
        blocker_types=("known_antibot_domain", "anti_bot_detected"),
        extraction_mode="browser_first",
        why="Indeed blocks HTTP scrapers and enforces aggressive rate limits and fingerprinting.",
        recommended="browser runtime + proxy rotation, or Indeed Publisher API",
    ),
    HardDomainProfile(
        domain_pattern="glassdoor.com",
        blocker_types=("known_antibot_domain", "anti_bot_detected", "login_required"),
        extraction_mode="manual_review_needed",
        why="Glassdoor requires login for most content and blocks bots at the infrastructure level.",
        recommended="browser runtime with authenticated session",
    ),
    HardDomainProfile(
        domain_pattern="yelp.com",
        blocker_types=("known_antibot_domain", "anti_bot_detected"),
        extraction_mode="browser_first",
        why="Yelp uses bot detection and rate limiting on listing pages.",
        recommended="browser runtime + proxy rotation, or Yelp Fusion API",
        has_official_api=True,
        official_api_name="Yelp Fusion API",
    ),
    HardDomainProfile(
        domain_pattern="zillow.com",
        blocker_types=("known_antibot_domain", "anti_bot_detected"),
        extraction_mode="browser_first",
        why="Zillow uses bot detection and dynamic JS loading for listings.",
        recommended="browser runtime + proxy rotation, or Zillow API",
    ),
    HardDomainProfile(
        domain_pattern="ebay.",
        blocker_types=("known_antibot_domain", "anti_bot_detected"),
        extraction_mode="browser_first",
        why=(
            "eBay uses Akamai EdgeSuite bot protection. Plain HTTP requests return 503; "
            "headless Playwright without proxies gets Access Denied (300-byte block page). "
            "Residential proxy rotation is required for reliable extraction."
        ),
        recommended="browser runtime + proxy rotation, or eBay Browse API",
        has_official_api=True,
        official_api_name="eBay Browse API",
    ),
]


def lookup_hard_domain(url: str) -> HardDomainProfile | None:
    try:
        parsed = urlparse(str(url or "").lower())
        domain = parsed.netloc
        path = parsed.path or "/"
    except Exception:
        return None

    for profile in HARD_DOMAINS:
        if profile.matches(domain, path):
            return profile

    return None


def build_hard_domain_note(profile: HardDomainProfile, domain: str) -> str:
    if profile.extraction_mode == "browser_first":
        action = (
            "Plain HTTP will be blocked; browser runtime will be launched automatically. "
            "Without rotating residential proxies results will likely be empty."
        )
    else:
        action = (
            "Automatic scraping is not feasible here. "
            "Manual review or an official API is required."
        )

    note = (
        f"[KNOWN HARD DOMAIN] {domain} — {action} "
        f"Reason: {profile.why} "
        f"Recommended approach: {profile.recommended}."
    )
    if profile.has_official_api:
        note += f" Official API available: {profile.official_api_name}."
    return note
