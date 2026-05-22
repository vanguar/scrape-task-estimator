from __future__ import annotations

from app.schemas import EffortEstimate, PriceEstimate


HOURLY_BANDS = {
    "easy": (15, 28),
    "medium": (20, 40),
    "hard": (30, 60),
    "expert": (50, 100),
}


def estimate_effort(
    level: str,
    target_count: int,
    field_count: int,
    scope_signals: list[str] | None = None,
) -> EffortEstimate:
    scope_signals = scope_signals or []

    if level == "easy":
        hours_min, hours_max = 2, 5
        confidence = "high"
    elif level == "medium":
        hours_min, hours_max = 4, 10
        confidence = "medium"
    elif level == "hard":
        hours_min, hours_max = 10, 22
        confidence = "medium"
    else:
        hours_min, hours_max = 20, 48
        confidence = "low"

    if target_count > 1:
        extra_targets = target_count - 1
        hours_min += extra_targets * 1
        hours_max += extra_targets * 3

    if field_count >= 8:
        hours_max += 2
    elif field_count >= 5:
        hours_max += 1

    if "ongoing_work_scope" in scope_signals:
        hours_max += 1

    if "large_volume_scope" in scope_signals:
        hours_min += 2
        hours_max += 6

    if "auth_related_scope" in scope_signals:
        hours_min += 2
        hours_max += 5

    if "anti_bot_related_scope" in scope_signals:
        hours_min += 3
        hours_max += 8

    return EffortEstimate(
        hours_min=hours_min,
        hours_max=hours_max,
        confidence=confidence,
    )


def estimate_price(
    level: str,
    effort: EffortEstimate,
    bid_recommendation: str | None = None,
) -> PriceEstimate:
    hourly_min, hourly_max = HOURLY_BANDS[level]

    fixed_min = int(effort.hours_min * hourly_min)
    fixed_max = int(effort.hours_max * hourly_max)

    if bid_recommendation == "avoid_fixed_price":
        fixed_max = int(fixed_max * 1.10)
    elif bid_recommendation == "high_risk":
        fixed_max = int(fixed_max * 1.20)

    return PriceEstimate(
        currency="USD",
        fixed_price_min=fixed_min,
        fixed_price_max=fixed_max,
        hourly_equivalent_min=hourly_min,
        hourly_equivalent_max=hourly_max,
        basis=(
            "Rule-based estimate from calibrated complexity band, effort, "
            "scope signals, and bid posture. This is a heuristic, not live marketplace pricing."
        ),
    )