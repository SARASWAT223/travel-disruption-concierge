from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    AgentAction,
    CaseStatus,
    DisruptionCase,
    FlightSegment,
    HotelBooking,
    SegmentStatus,
)
from app.providers import get_flight_provider, mock_hotel_provider
from app.providers.base import FlightOption
from app.services.events import event_bus
from app.services.notify import notify_member, record_metric
from app.services.policy import score_option


class ConciergeAgent:
    """LangChain-style tool-orchestrated rebooking agent (no external LLM required for demo)."""

    def __init__(self) -> None:
        self.flight_provider = get_flight_provider()
        self.hotel_provider = mock_hotel_provider

    async def _log(
        self,
        db: Session,
        case: DisruptionCase,
        member_id: str,
        event_type: str,
        message: str,
        payload: dict | None = None,
    ) -> AgentAction:
        action = AgentAction(
            case_id=case.id,
            event_type=event_type,
            message=message,
            payload_json=json.dumps(payload or {}, default=str),
        )
        db.add(action)
        db.commit()
        db.refresh(action)
        await event_bus.publish(
            member_id,
            event_type,
            {"case_id": case.id, "message": message, "payload": payload or {}},
        )
        return action

    async def search_flights(
        self,
        origin: str,
        destination: str,
        departure_date: str,
        cabin: str,
    ) -> list[FlightOption]:
        return await self.flight_provider.search_alternatives(
            origin, destination, departure_date, cabin=cabin, max_results=5
        )

    def score_options(
        self,
        options: list[FlightOption],
        original_fare: float,
        original_arrival: datetime,
    ) -> list[FlightOption]:
        scored = [score_option(o, original_fare, original_arrival) for o in options]
        scored.sort(key=lambda o: o.score, reverse=True)
        return scored

    async def book_flight(self, option: FlightOption, passenger_name: str) -> dict:
        return await self.flight_provider.book(option, passenger_name)

    async def adjust_hotel(
        self,
        hotel: HotelBooking,
        new_arrival: datetime,
        reason: str,
    ) -> dict:
        # Shift check-in to arrival day if traveler arrives later
        check_in = datetime(new_arrival.year, new_arrival.month, new_arrival.day, 15, 0)
        nights = max(1, (hotel.check_out.date() - hotel.check_in.date()).days)
        # Keep same length of stay unless arrival pushes past original checkout
        check_out = check_in + timedelta(days=nights)
        if check_out <= check_in:
            check_out = check_in + timedelta(days=2)
        result = await self.hotel_provider.adjust_stay(
            hotel.id, check_in, check_out, reason
        )
        hotel.check_in = check_in
        hotel.check_out = check_out
        hotel.confirmation = result["confirmation"]
        hotel.notes = reason
        return result

    async def handle_case(self, db: Session, case_id: str) -> DisruptionCase:
        case = db.get(DisruptionCase, case_id)
        if not case:
            raise ValueError(f"Case {case_id} not found")

        itinerary = case.itinerary
        member = itinerary.member
        member_id = member.id

        case.status = CaseStatus.EVALUATING.value
        db.commit()

        await self._log(
            db,
            case,
            member_id,
            "agent.thinking",
            "Evaluating rebooking options within your card policy…",
            {"disruption_type": case.disruption_type},
        )
        await asyncio.sleep(0.8)

        active_segments = sorted(
            [s for s in itinerary.segments if s.is_active],
            key=lambda s: s.sequence,
        )
        affected = next(
            (s for s in active_segments if s.id == case.affected_segment_id),
            active_segments[0] if active_segments else None,
        )
        if not affected:
            case.status = CaseStatus.RESOLVED.value
            db.commit()
            return case

        # Rebook from affected origin through final destination
        final_dest = active_segments[-1].destination
        original_fare = sum(s.fare for s in active_segments)
        original_arrival = active_segments[-1].arrival_at
        cabin = affected.cabin

        options = await self.search_flights(
            origin=affected.origin,
            destination=final_dest,
            departure_date=affected.departure_at.isoformat(),
            cabin=cabin,
        )
        scored = self.score_options(options, original_fare, original_arrival)

        await self._log(
            db,
            case,
            member_id,
            "agent.thinking",
            f"Ranked {len(scored)} alternatives. Top pick: "
            f"{scored[0].airline} {scored[0].flight_number} (score {scored[0].score}).",
            {
                "options": [
                    {
                        "id": o.id,
                        "airline": o.airline,
                        "flight_number": o.flight_number,
                        "departure_at": o.departure_at.isoformat(),
                        "arrival_at": o.arrival_at.isoformat(),
                        "price": o.price,
                        "score": o.score,
                        "within_policy": o.within_policy,
                        "score_breakdown": o.score_breakdown,
                    }
                    for o in scored
                ]
            },
        )
        await asyncio.sleep(0.6)

        # Prefer highest-scoring in-policy option
        chosen = next((o for o in scored if o.within_policy), None)
        if not chosen:
            chosen = scored[0]
            if not settings.auto_approve:
                case.status = CaseStatus.NEEDS_APPROVAL.value
                case.selected_option_json = json.dumps(
                    {"options": [o.__dict__ for o in scored]}, default=str
                )
                db.commit()
                await self._log(
                    db,
                    case,
                    member_id,
                    "agent.thinking",
                    "No option fully within policy — awaiting your approval.",
                    {"options": [o.id for o in scored]},
                )
                return case

        case.status = CaseStatus.REBOOKING.value
        case.selected_option_json = json.dumps(
            {
                "id": chosen.id,
                "airline": chosen.airline,
                "flight_number": chosen.flight_number,
                "price": chosen.price,
                "score": chosen.score,
                "departure_at": chosen.departure_at.isoformat(),
                "arrival_at": chosen.arrival_at.isoformat(),
                "origin": chosen.origin,
                "destination": chosen.destination,
                "cabin": chosen.cabin,
            },
            default=str,
        )
        db.commit()

        booking = await self.book_flight(chosen, member.name)

        # Retire disrupted onward segments; add new segment
        for seg in active_segments:
            if seg.sequence >= affected.sequence:
                seg.is_active = False
                if seg.status != SegmentStatus.CANCELLED.value:
                    seg.status = SegmentStatus.REBOOKED.value

        new_seg = FlightSegment(
            id=f"seg_{uuid4().hex[:8]}",
            itinerary_id=itinerary.id,
            sequence=affected.sequence,
            airline=chosen.airline,
            flight_number=chosen.flight_number,
            origin=chosen.origin,
            destination=chosen.destination,
            departure_at=chosen.departure_at,
            arrival_at=chosen.arrival_at,
            cabin=chosen.cabin,
            status=SegmentStatus.SCHEDULED.value,
            fare=chosen.price,
            confirmation=booking["confirmation"],
            is_active=True,
        )
        db.add(new_seg)
        db.commit()

        await self._log(
            db,
            case,
            member_id,
            "flight.rebooked",
            (
                f"Rebooked on {chosen.airline} {chosen.flight_number} "
                f"{chosen.origin}→{chosen.destination}. Confirmation {booking['confirmation']}."
            ),
            {"booking": booking, "option_id": chosen.id},
        )
        record_metric(db, "rebook_success", 1.0, {"case_id": case.id})

        hotel_result = None
        if itinerary.hotel:
            hotel_result = await self.adjust_hotel(
                itinerary.hotel,
                chosen.arrival_at,
                reason=f"Adjusted for rebooking after {case.disruption_type}",
            )
            db.commit()
            await self._log(
                db,
                case,
                member_id,
                "hotel.updated",
                (
                    f"Hotel stay updated at {itinerary.hotel.name}. "
                    f"New check-in {itinerary.hotel.check_in.date().isoformat()}."
                ),
                {"hotel": hotel_result},
            )

        await notify_member(
            db,
            member_id=member_id,
            case_id=case.id,
            title="Your trip has been rebooked",
            body=(
                f"Waypoint rebooked you on {chosen.airline} {chosen.flight_number} "
                f"departing {chosen.departure_at.strftime('%b %d %H:%M')}. "
                f"Confirmation: {booking['confirmation']}."
            ),
        )

        case.status = CaseStatus.RESOLVED.value
        case.resolved_at = datetime.utcnow()
        db.commit()

        steps = db.query(AgentAction).filter(AgentAction.case_id == case.id).count()
        record_metric(db, "steps_to_confirm", float(steps), {"case_id": case.id})
        if case.detection_latency_ms is not None:
            record_metric(
                db,
                "detection_latency_ms",
                float(case.detection_latency_ms),
                {"case_id": case.id},
            )

        await self._log(
            db,
            case,
            member_id,
            "case.resolved",
            "All set — flight and hotel confirmed. Safe travels.",
            {"case_id": case.id, "steps": steps},
        )
        db.refresh(case)
        return case


concierge_agent = ConciergeAgent()
