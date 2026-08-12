from __future__ import annotations

from datetime import datetime, timedelta

from app.models import FlightSegment, SegmentStatus
from app.providers.base import FlightOption, FlightStatus
from app.services.detection import detect_from_status, detect_missed_connection
from app.services.policy import evaluate_policy, score_option


def _seg(
    flight: str,
    origin: str,
    dest: str,
    dep: datetime,
    arr: datetime,
    seq: int = 1,
) -> FlightSegment:
    return FlightSegment(
        id=f"seg_{flight}",
        itinerary_id="itin",
        sequence=seq,
        airline="BA",
        flight_number=flight,
        origin=origin,
        destination=dest,
        departure_at=dep,
        arrival_at=arr,
        cabin="BUSINESS",
        status=SegmentStatus.SCHEDULED.value,
        delay_minutes=0,
        fare=1000.0,
        confirmation="X",
        is_active=True,
    )


def test_detect_cancellation():
    base = datetime(2026, 8, 1, 10, 0)
    seg = _seg("BA112", "JFK", "LHR", base, base + timedelta(hours=7))
    status = FlightStatus(flight_number="BA112", status="CANCELLED")
    result = detect_from_status(seg, status)
    assert result.detected
    assert result.disruption_type.value == "CANCELLED"
    assert result.severity == "CRITICAL"


def test_detect_missed_connection():
    base = datetime(2026, 8, 1, 10, 0)
    inbound = _seg("BA112", "JFK", "LHR", base, base + timedelta(hours=7), 1)
    outbound = _seg(
        "BA304",
        "LHR",
        "CDG",
        base + timedelta(hours=9),
        base + timedelta(hours=10),
        2,
    )
    result = detect_missed_connection(inbound, outbound, inbound_delay_minutes=150, mct_minutes=60)
    assert result.detected
    assert result.disruption_type.value == "MISSED_CONNECTION"


def test_detect_long_delay():
    base = datetime(2026, 8, 1, 10, 0)
    seg = _seg("BA112", "JFK", "LHR", base, base + timedelta(hours=7))
    status = FlightStatus(flight_number="BA112", status="DELAYED", delay_minutes=210)
    result = detect_from_status(seg, status)
    assert result.detected
    assert result.disruption_type.value == "DELAY"


def test_no_disruption_when_on_time():
    base = datetime(2026, 8, 1, 10, 0)
    seg = _seg("BA112", "JFK", "LHR", base, base + timedelta(hours=7))
    status = FlightStatus(flight_number="BA112", status="SCHEDULED", delay_minutes=0)
    result = detect_from_status(seg, status)
    assert not result.detected


def test_policy_rejects_low_cabin():
    base = datetime(2026, 8, 1, 18, 0)
    option = FlightOption(
        id="o1",
        airline="UA",
        flight_number="UA1",
        origin="JFK",
        destination="CDG",
        departure_at=base,
        arrival_at=base + timedelta(hours=8),
        cabin="ECONOMY",
        price=400.0,
    )
    result = evaluate_policy(option, original_fare=2000.0, original_arrival=base + timedelta(hours=7))
    assert not result.allowed
    assert any("Cabin" in r for r in result.reasons)


def test_score_prefers_faster_arrival():
    base = datetime(2026, 8, 1, 12, 0)
    original_arrival = base + timedelta(hours=8)
    fast = FlightOption(
        id="fast",
        airline="BA",
        flight_number="BA1",
        origin="JFK",
        destination="CDG",
        departure_at=base,
        arrival_at=base + timedelta(hours=7),
        cabin="BUSINESS",
        price=2100.0,
        alliance="oneworld",
    )
    slow = FlightOption(
        id="slow",
        airline="AF",
        flight_number="AF1",
        origin="JFK",
        destination="CDG",
        departure_at=base + timedelta(hours=2),
        arrival_at=base + timedelta(hours=14),
        cabin="BUSINESS",
        price=1800.0,
        alliance="SkyTeam",
        stops=1,
        layover_minutes=120,
    )
    score_option(fast, 2000.0, original_arrival)
    score_option(slow, 2000.0, original_arrival)
    assert fast.score > slow.score
