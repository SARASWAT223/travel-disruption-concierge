from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from app.config import settings
from app.models import DisruptionType, FlightSegment, SegmentStatus
from app.providers.base import FlightStatus


@dataclass
class DetectionResult:
    detected: bool
    disruption_type: Optional[DisruptionType] = None
    severity: str = "LOW"
    reason: str = ""
    affected_segment: Optional[FlightSegment] = None


def detect_from_status(
    segment: FlightSegment,
    status: FlightStatus,
    next_segment: Optional[FlightSegment] = None,
    mct_minutes: Optional[int] = None,
) -> DetectionResult:
    mct = mct_minutes if mct_minutes is not None else settings.mct_minutes
    status_upper = status.status.upper()

    if status_upper == "CANCELLED" or segment.status == SegmentStatus.CANCELLED.value:
        return DetectionResult(
            detected=True,
            disruption_type=DisruptionType.CANCELLED,
            severity="CRITICAL",
            reason=f"Flight {segment.flight_number} has been cancelled.",
            affected_segment=segment,
        )

    if status_upper == "DIVERTED" or status.diverted_to:
        dest = status.diverted_to or "alternate airport"
        return DetectionResult(
            detected=True,
            disruption_type=DisruptionType.DIVERSION,
            severity="HIGH",
            reason=f"Flight {segment.flight_number} diverted to {dest}.",
            affected_segment=segment,
        )

    delay = max(status.delay_minutes or 0, segment.delay_minutes or 0)
    if delay >= 180:
        return DetectionResult(
            detected=True,
            disruption_type=DisruptionType.DELAY,
            severity="HIGH",
            reason=f"Flight {segment.flight_number} delayed by {delay} minutes.",
            affected_segment=segment,
        )

    if next_segment and delay > 0:
        effective_arrival = segment.arrival_at + timedelta(minutes=delay)
        connection_buffer = (
            next_segment.departure_at - effective_arrival
        ).total_seconds() / 60.0
        if connection_buffer < mct:
            return DetectionResult(
                detected=True,
                disruption_type=DisruptionType.MISSED_CONNECTION,
                severity="CRITICAL",
                reason=(
                    f"Delay of {delay}m on {segment.flight_number} leaves only "
                    f"{int(connection_buffer)}m before {next_segment.flight_number} "
                    f"(MCT {mct}m)."
                ),
                affected_segment=segment,
            )

    return DetectionResult(detected=False)


def detect_missed_connection(
    inbound: FlightSegment,
    outbound: FlightSegment,
    inbound_delay_minutes: int,
    mct_minutes: Optional[int] = None,
) -> DetectionResult:
    inbound.delay_minutes = inbound_delay_minutes
    status = FlightStatus(
        flight_number=inbound.flight_number,
        status="DELAYED",
        delay_minutes=inbound_delay_minutes,
    )
    return detect_from_status(inbound, status, next_segment=outbound, mct_minutes=mct_minutes)
