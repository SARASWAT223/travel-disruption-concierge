from __future__ import annotations

from datetime import datetime
from typing import Callable

from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.demo.seed import reset_demo_data
from app.models import FlightSegment, Itinerary, SegmentStatus
from app.providers.base import FlightStatus
from app.providers.mock_flight import mock_flight_provider
from app.services.monitor import monitor


SCENARIOS = {
    "cancellation": {
        "id": "cancellation",
        "title": "Flight cancellation",
        "description": "BA112 JFK→LHR is cancelled. Waypoint rebooks end-to-end to CDG and adjusts the hotel.",
        "flight_number": "BA112",
    },
    "missed_connection": {
        "id": "missed_connection",
        "title": "Missed connection",
        "description": "BA112 delays 150 minutes — connection to BA304 falls below MCT.",
        "flight_number": "BA112",
    },
    "long_delay": {
        "id": "long_delay",
        "title": "Long delay",
        "description": "BA112 delayed 3+ hours. Agent evaluates whether to hold or rebook.",
        "flight_number": "BA112",
    },
}


def list_scenarios() -> list[dict]:
    return list(SCENARIOS.values())


def _active_itinerary(db: Session) -> Itinerary:
    itin = (
        db.query(Itinerary)
        .options(
            joinedload(Itinerary.segments),
            joinedload(Itinerary.hotel),
            joinedload(Itinerary.member),
        )
        .filter(Itinerary.member_id == settings.member_id, Itinerary.status == "ACTIVE")
        .first()
    )
    if not itin:
        itin = reset_demo_data(db)
        itin = (
            db.query(Itinerary)
            .options(
                joinedload(Itinerary.segments),
                joinedload(Itinerary.hotel),
                joinedload(Itinerary.member),
            )
            .filter(Itinerary.id == itin.id)
            .one()
        )
    return itin


def _segment_by_flight(itin: Itinerary, flight_number: str) -> FlightSegment | None:
    for s in itin.segments:
        if s.is_active and s.flight_number.upper() == flight_number.upper():
            return s
    return None


def trigger_cancellation(db: Session) -> dict:
    itin = _active_itinerary(db)
    seg = _segment_by_flight(itin, "BA112")
    if not seg:
        reset_demo_data(db)
        itin = _active_itinerary(db)
        seg = _segment_by_flight(itin, "BA112")
    if not seg:
        raise ValueError("Active BA112 segment not found — reset the demo first.")
    status = FlightStatus(flight_number="BA112", status="CANCELLED", delay_minutes=0)
    mock_flight_provider.inject_status("BA112", status)
    seg.status = SegmentStatus.SCHEDULED.value  # monitor will flip on detect
    db.commit()
    monitor.injection_times["BA112"] = datetime.utcnow()
    return {
        "scenario": "cancellation",
        "injected": status.__dict__,
        "message": "Cancellation injected for BA112. Monitor will detect shortly.",
    }


def trigger_missed_connection(db: Session) -> dict:
    itin = _active_itinerary(db)
    seg = _segment_by_flight(itin, "BA112")
    if not seg:
        reset_demo_data(db)
        itin = _active_itinerary(db)
        seg = _segment_by_flight(itin, "BA112")
    if not seg:
        raise ValueError("Active BA112 segment not found — reset the demo first.")
    status = FlightStatus(flight_number="BA112", status="DELAYED", delay_minutes=150)
    mock_flight_provider.inject_status("BA112", status)
    db.commit()
    monitor.injection_times["BA112"] = datetime.utcnow()
    return {
        "scenario": "missed_connection",
        "injected": status.__dict__,
        "message": "150-minute delay injected — missed connection expected vs BA304.",
    }


def trigger_long_delay(db: Session) -> dict:
    itin = _active_itinerary(db)
    # Delay the final/only meaningful long haul without necessarily missing MCT if single-hop after reset
    seg = _segment_by_flight(itin, "BA112")
    if not seg:
        reset_demo_data(db)
        itin = _active_itinerary(db)
        seg = _segment_by_flight(itin, "BA112")
    if not seg:
        raise ValueError("Active BA112 segment not found — reset the demo first.")
    status = FlightStatus(flight_number="BA112", status="DELAYED", delay_minutes=210)
    mock_flight_provider.inject_status("BA112", status)
    db.commit()
    monitor.injection_times["BA112"] = datetime.utcnow()
    return {
        "scenario": "long_delay",
        "injected": status.__dict__,
        "message": "210-minute delay injected for BA112.",
    }


TRIGGERS: dict[str, Callable[[Session], dict]] = {
    "cancellation": trigger_cancellation,
    "missed_connection": trigger_missed_connection,
    "long_delay": trigger_long_delay,
}


def trigger_scenario(db: Session, scenario_id: str) -> dict:
    if scenario_id not in TRIGGERS:
        raise KeyError(f"Unknown scenario: {scenario_id}")
    return TRIGGERS[scenario_id](db)
