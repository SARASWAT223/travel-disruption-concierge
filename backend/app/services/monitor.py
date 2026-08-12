from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from uuid import uuid4

from sqlalchemy.orm import joinedload

from app.config import settings
from app.models import (
    CaseStatus,
    DisruptionCase,
    Itinerary,
    SegmentStatus,
    SessionLocal,
)
from app.providers import get_flight_provider
from app.providers.mock_flight import mock_flight_provider
from app.agent.concierge import concierge_agent
from app.services.detection import detect_from_status
from app.services.events import event_bus
from app.services.notify import record_metric

logger = logging.getLogger(__name__)


class DisruptionMonitor:
    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._running = False
        self._handling: set[str] = set()
        # Track pending scenario injection times for latency metrics
        self.injection_times: dict[str, datetime] = {}

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._loop())
        logger.info("Disruption monitor started")

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _loop(self) -> None:
        while self._running:
            try:
                cases = await self.poll_once()
                for case_id in cases:
                    asyncio.create_task(self._handle_case(case_id))
            except Exception:
                logger.exception("Monitor poll failed")
            await asyncio.sleep(settings.monitor_interval_seconds)

    async def poll_once(self) -> list[str]:
        db = SessionLocal()
        opened: list[str] = []
        try:
            itineraries = (
                db.query(Itinerary)
                .options(
                    joinedload(Itinerary.segments),
                    joinedload(Itinerary.member),
                    joinedload(Itinerary.cases),
                )
                .filter(Itinerary.status == "ACTIVE")
                .all()
            )
            provider = get_flight_provider()
            # Always honor mock overrides for demo scenarios
            status_source = mock_flight_provider

            for itinerary in itineraries:
                open_cases = [
                    c
                    for c in itinerary.cases
                    if c.status
                    not in (CaseStatus.RESOLVED.value,)
                ]
                if open_cases:
                    continue

                segments = sorted(
                    [s for s in itinerary.segments if s.is_active],
                    key=lambda s: s.sequence,
                )
                for i, segment in enumerate(segments):
                    if segment.status in (
                        SegmentStatus.COMPLETED.value,
                        SegmentStatus.REBOOKED.value,
                    ):
                        continue

                    # Prefer injected mock status for demo; also query provider
                    status = await status_source.get_status(
                        segment.flight_number,
                        segment.departure_at.isoformat(),
                    )
                    if status.status == "SCHEDULED" and status.delay_minutes == 0:
                        status = await provider.get_status(
                            segment.flight_number,
                            segment.departure_at.isoformat(),
                        )

                    next_seg = segments[i + 1] if i + 1 < len(segments) else None
                    result = detect_from_status(segment, status, next_seg)
                    if not result.detected:
                        continue

                    # Reflect status onto segment
                    if result.disruption_type and result.disruption_type.value == "CANCELLED":
                        segment.status = SegmentStatus.CANCELLED.value
                    elif status.delay_minutes:
                        segment.delay_minutes = status.delay_minutes
                        segment.status = SegmentStatus.DELAYED.value

                    injected_at = self.injection_times.pop(segment.flight_number.upper(), None)
                    latency_ms = None
                    if injected_at:
                        latency_ms = int(
                            (datetime.utcnow() - injected_at).total_seconds() * 1000
                        )

                    case = DisruptionCase(
                        id=f"case_{uuid4().hex[:8]}",
                        itinerary_id=itinerary.id,
                        disruption_type=result.disruption_type.value,
                        severity=result.severity,
                        reason=result.reason,
                        status=CaseStatus.OPEN.value,
                        affected_segment_id=segment.id,
                        detection_latency_ms=latency_ms,
                    )
                    db.add(case)
                    db.commit()
                    case_id = case.id

                    await event_bus.publish(
                        itinerary.member_id,
                        "disruption.detected",
                        {
                            "case_id": case_id,
                            "type": case.disruption_type,
                            "severity": case.severity,
                            "reason": case.reason,
                            "detection_latency_ms": latency_ms,
                        },
                    )
                    if latency_ms is not None:
                        record_metric(
                            db,
                            "detection_latency_ms",
                            float(latency_ms),
                            {"case_id": case_id},
                        )

                    opened.append(case_id)
                    break  # one case per itinerary at a time
        finally:
            db.close()
        return opened

    async def _handle_case(self, case_id: str) -> None:
        if case_id in self._handling:
            return
        self._handling.add(case_id)
        db = SessionLocal()
        try:
            case = (
                db.query(DisruptionCase)
                .options(
                    joinedload(DisruptionCase.itinerary).joinedload(Itinerary.member),
                    joinedload(DisruptionCase.itinerary).joinedload(Itinerary.segments),
                    joinedload(DisruptionCase.itinerary).joinedload(Itinerary.hotel),
                )
                .filter(DisruptionCase.id == case_id)
                .one()
            )
            # Refresh agent provider in case Amadeus creds changed
            concierge_agent.flight_provider = get_flight_provider()
            await concierge_agent.handle_case(db, case.id)
        except Exception:
            logger.exception("Failed handling case %s", case_id)
        finally:
            db.close()
            self._handling.discard(case_id)


monitor = DisruptionMonitor()
