from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.demo.scenarios import list_scenarios, trigger_scenario
from app.demo.seed import reset_demo_data
from app.models import (
    DisruptionCase,
    Itinerary,
    Member,
    MetricEvent,
    Notification,
    get_db,
)
from app.schemas import (
    CaseOut,
    ItineraryOut,
    MemberOut,
    MessageOut,
    MetricsOut,
    NotificationOut,
    ScenarioOut,
)
from app.services.events import event_bus
from app.agent.concierge import concierge_agent
from app.providers import get_flight_provider

router = APIRouter()


@router.get("/member/me", response_model=MemberOut)
def get_member(db: Session = Depends(get_db)):
    member = db.get(Member, settings.member_id)
    if not member:
        raise HTTPException(404, "Member not found — reset the demo")
    return member


@router.get("/itinerary", response_model=ItineraryOut)
def get_itinerary(db: Session = Depends(get_db)):
    itin = (
        db.query(Itinerary)
        .options(joinedload(Itinerary.segments), joinedload(Itinerary.hotel))
        .filter(Itinerary.member_id == settings.member_id, Itinerary.status == "ACTIVE")
        .first()
    )
    if not itin:
        raise HTTPException(404, "No active itinerary")
    # Sort segments for response
    itin.segments.sort(key=lambda s: (not s.is_active, s.sequence))
    return itin


@router.get("/disruptions", response_model=list[CaseOut])
def list_disruptions(db: Session = Depends(get_db)):
    cases = (
        db.query(DisruptionCase)
        .options(
            joinedload(DisruptionCase.actions),
            joinedload(DisruptionCase.notifications),
        )
        .join(Itinerary)
        .filter(Itinerary.member_id == settings.member_id)
        .order_by(DisruptionCase.detected_at.desc())
        .all()
    )
    return cases


@router.get("/cases/{case_id}", response_model=CaseOut)
def get_case(case_id: str, db: Session = Depends(get_db)):
    case = (
        db.query(DisruptionCase)
        .options(
            joinedload(DisruptionCase.actions),
            joinedload(DisruptionCase.notifications),
        )
        .filter(DisruptionCase.id == case_id)
        .first()
    )
    if not case:
        raise HTTPException(404, "Case not found")
    return case


@router.post("/cases/{case_id}/approve", response_model=CaseOut)
async def approve_case(case_id: str, db: Session = Depends(get_db)):
    case = (
        db.query(DisruptionCase)
        .options(
            joinedload(DisruptionCase.itinerary).joinedload(Itinerary.member),
            joinedload(DisruptionCase.itinerary).joinedload(Itinerary.segments),
            joinedload(DisruptionCase.itinerary).joinedload(Itinerary.hotel),
            joinedload(DisruptionCase.actions),
            joinedload(DisruptionCase.notifications),
        )
        .filter(DisruptionCase.id == case_id)
        .first()
    )
    if not case:
        raise HTTPException(404, "Case not found")
    if case.status == "RESOLVED":
        return case
    concierge_agent.flight_provider = get_flight_provider()
    await concierge_agent.handle_case(db, case.id)
    db.refresh(case)
    return (
        db.query(DisruptionCase)
        .options(
            joinedload(DisruptionCase.actions),
            joinedload(DisruptionCase.notifications),
        )
        .filter(DisruptionCase.id == case_id)
        .one()
    )


@router.get("/notifications", response_model=list[NotificationOut])
def list_notifications(db: Session = Depends(get_db)):
    return (
        db.query(Notification)
        .filter(Notification.member_id == settings.member_id)
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )


@router.get("/demo/scenarios", response_model=list[ScenarioOut])
def get_scenarios():
    return list_scenarios()


@router.post("/demo/scenarios/{scenario_id}/trigger", response_model=MessageOut)
def post_trigger(scenario_id: str, db: Session = Depends(get_db)):
    try:
        detail = trigger_scenario(db, scenario_id)
    except KeyError:
        raise HTTPException(404, f"Unknown scenario: {scenario_id}")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return MessageOut(message=detail["message"], detail=detail)


@router.post("/demo/reset", response_model=ItineraryOut)
def post_reset(db: Session = Depends(get_db)):
    itin = reset_demo_data(db)
    itin = (
        db.query(Itinerary)
        .options(joinedload(Itinerary.segments), joinedload(Itinerary.hotel))
        .filter(Itinerary.id == itin.id)
        .one()
    )
    return itin


@router.get("/metrics", response_model=MetricsOut)
def get_metrics(db: Session = Depends(get_db)):
    def avg_for(name: str) -> float | None:
        val = db.query(func.avg(MetricEvent.value)).filter(MetricEvent.name == name).scalar()
        return float(val) if val is not None else None

    successes = (
        db.query(func.count(MetricEvent.id))
        .filter(MetricEvent.name == "rebook_success")
        .scalar()
        or 0
    )
    cases = db.query(func.count(DisruptionCase.id)).scalar() or 0
    rate = (successes / cases) if cases else None

    return MetricsOut(
        detection_latency_ms_avg=avg_for("detection_latency_ms"),
        rebook_success_rate=rate,
        steps_to_confirm_avg=avg_for("steps_to_confirm"),
        totals={
            "cases": cases,
            "rebook_successes": successes,
            "provider": "amadeus+mock" if settings.amadeus_enabled else "mock",
        },
    )


@router.get("/health")
def health():
    return {
        "status": "ok",
        "app": settings.app_name,
        "amadeus": settings.amadeus_enabled,
    }
