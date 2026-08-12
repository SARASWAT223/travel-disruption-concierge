from __future__ import annotations

from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    AgentAction,
    DisruptionCase,
    FlightSegment,
    HotelBooking,
    Itinerary,
    Member,
    MetricEvent,
    Notification,
    SegmentStatus,
)


def seed_demo_data(db: Session) -> Itinerary:
    """Create the default JFK→LHR→CDG + Paris hotel itinerary if missing."""
    existing = db.get(Member, settings.member_id)
    if existing:
        itin = (
            db.query(Itinerary)
            .filter(Itinerary.member_id == settings.member_id, Itinerary.status == "ACTIVE")
            .first()
        )
        if itin:
            return itin

    member = Member(
        id=settings.member_id,
        name="Alex Rivera",
        email="alex.rivera@example.com",
        phone="+1-555-0142",
        card_tier="Platinum",
    )
    db.add(member)

    base = datetime.utcnow().replace(minute=0, second=0, microsecond=0) + timedelta(hours=6)
    itinerary = Itinerary(
        id="itin_paris_001",
        member_id=member.id,
        title="New York → Paris",
        origin="JFK",
        destination="CDG",
        status="ACTIVE",
    )
    db.add(itinerary)

    seg1 = FlightSegment(
        id="seg_jfk_lhr",
        itinerary_id=itinerary.id,
        sequence=1,
        airline="British Airways",
        flight_number="BA112",
        origin="JFK",
        destination="LHR",
        departure_at=base,
        arrival_at=base + timedelta(hours=7),
        cabin="BUSINESS",
        status=SegmentStatus.SCHEDULED.value,
        fare=1850.0,
        confirmation="BA9XK2",
        is_active=True,
    )
    seg2 = FlightSegment(
        id="seg_lhr_cdg",
        itinerary_id=itinerary.id,
        sequence=2,
        airline="British Airways",
        flight_number="BA304",
        origin="LHR",
        destination="CDG",
        departure_at=base + timedelta(hours=9),  # 2h connection
        arrival_at=base + timedelta(hours=10, minutes=15),
        cabin="BUSINESS",
        status=SegmentStatus.SCHEDULED.value,
        fare=420.0,
        confirmation="BA9XK2",
        is_active=True,
    )
    db.add_all([seg1, seg2])

    hotel = HotelBooking(
        id="htl_paris_001",
        itinerary_id=itinerary.id,
        name="Hôtel de Crillon, A Rosewood Hotel",
        city="Paris",
        check_in=(base + timedelta(hours=12)).replace(hour=15, minute=0),
        check_out=(base + timedelta(days=4)).replace(hour=11, minute=0),
        confirmation="CRIL-48291",
        nightly_rate=980.0,
        notes="",
    )
    db.add(hotel)
    db.commit()
    db.refresh(itinerary)
    return itinerary


def reset_demo_data(db: Session) -> Itinerary:
    """Wipe demo state and reseed a clean itinerary."""
    from app.providers.mock_flight import mock_flight_provider

    mock_flight_provider.clear_overrides()

    # Delete in FK-safe order
    db.query(AgentAction).delete()
    db.query(Notification).delete()
    db.query(DisruptionCase).delete()
    db.query(FlightSegment).delete()
    db.query(HotelBooking).delete()
    db.query(Itinerary).delete()
    db.query(MetricEvent).delete()
    db.query(Member).delete()
    db.commit()
    return seed_demo_data(db)
