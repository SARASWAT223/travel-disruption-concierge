from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.config import settings
from app.providers.base import FlightOption

CABIN_RANK = {
    "ECONOMY": 0,
    "PREMIUM_ECONOMY": 1,
    "BUSINESS": 2,
    "FIRST": 3,
}


@dataclass
class PolicyResult:
    allowed: bool
    reasons: list[str]


def evaluate_policy(
    option: FlightOption,
    original_fare: float,
    original_arrival: datetime,
) -> PolicyResult:
    reasons: list[str] = []
    fare_delta = option.price - original_fare
    if fare_delta > settings.max_fare_delta:
        reasons.append(
            f"Fare delta ${fare_delta:.0f} exceeds policy max ${settings.max_fare_delta:.0f}"
        )

    floor = CABIN_RANK.get(settings.cabin_floor, 2)
    cabin = CABIN_RANK.get(option.cabin.upper(), 0)
    if cabin < floor:
        reasons.append(f"Cabin {option.cabin} below floor {settings.cabin_floor}")

    layover_hours = option.layover_minutes / 60.0
    if layover_hours > settings.max_layover_hours:
        reasons.append(
            f"Layover {layover_hours:.1f}h exceeds max {settings.max_layover_hours:.1f}h"
        )

    # Prefer same calendar day arrival when possible (soft — not a hard fail alone)
    if option.arrival_at.date() > original_arrival.date() + timedelta(days=1):
        reasons.append("Arrival more than one day later than original")

    return PolicyResult(allowed=len(reasons) == 0, reasons=reasons)


def score_option(
    option: FlightOption,
    original_fare: float,
    original_arrival: datetime,
    preferred_alliance: str = "oneworld",
) -> FlightOption:
    policy = evaluate_policy(option, original_fare, original_arrival)
    option.within_policy = policy.allowed

    arrival_delay_h = max(
        0.0, (option.arrival_at - original_arrival).total_seconds() / 3600.0
    )
    duration_h = (option.arrival_at - option.departure_at).total_seconds() / 3600.0
    fare_delta = option.price - original_fare
    connection_risk = 0.25 * option.stops + (0.1 if option.layover_minutes > 120 else 0.0)
    preference = 0.0 if option.alliance == preferred_alliance else 0.15

    # Lower is better; convert to 0–100 score (higher better)
    penalty = (
        arrival_delay_h * 12
        + duration_h * 2
        + max(0, fare_delta) / 50
        + connection_risk * 20
        + preference * 10
        + (0 if policy.allowed else 40)
    )
    option.score = round(max(0.0, 100.0 - penalty), 2)
    option.score_breakdown = {
        "arrival_delay_hours": round(arrival_delay_h, 2),
        "duration_hours": round(duration_h, 2),
        "fare_delta": round(fare_delta, 2),
        "connection_risk": round(connection_risk, 2),
        "preference_penalty": preference,
        "within_policy": policy.allowed,
        "policy_reasons": policy.reasons,
    }
    return option
