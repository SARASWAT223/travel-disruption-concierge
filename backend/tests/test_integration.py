from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import joinedload

from app.demo.scenarios import trigger_scenario
from app.demo.seed import reset_demo_data
from app.main import app
from app.models import CaseStatus, DisruptionCase, SessionLocal, init_db
from app.providers.mock_flight import mock_flight_provider
from app.services.monitor import monitor


@pytest.fixture(autouse=True)
def _clean_state():
    init_db()
    db = SessionLocal()
    try:
        reset_demo_data(db)
    finally:
        db.close()
    mock_flight_provider.clear_overrides()
    monitor.injection_times.clear()
    yield
    mock_flight_provider.clear_overrides()


def test_health():
    with TestClient(app) as client:
        res = client.get("/api/health")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"


def test_itinerary_seeded():
    with TestClient(app) as client:
        res = client.get("/api/itinerary")
        assert res.status_code == 200
        data = res.json()
        assert data["origin"] == "JFK"
        assert data["destination"] == "CDG"
        assert len(data["segments"]) >= 2


@pytest.mark.asyncio
async def test_trigger_cancellation_rebooks_end_to_end():
    with TestClient(app):
        db = SessionLocal()
        try:
            trigger_scenario(db, "cancellation")
            case_ids = await monitor.poll_once()
            assert case_ids, "Expected monitor to open a disruption case"
            case_id = case_ids[0]
            await monitor._handle_case(case_id)

            case = (
                db.query(DisruptionCase)
                .options(
                    joinedload(DisruptionCase.actions),
                    joinedload(DisruptionCase.notifications),
                )
                .filter(DisruptionCase.id == case_id)
                .one()
            )
            assert case.status == CaseStatus.RESOLVED.value
            assert case.actions, "Expected agent actions"
            assert case.notifications, "Expected member notifications"
            assert any(a.event_type == "flight.rebooked" for a in case.actions)
            assert any(a.event_type == "hotel.updated" for a in case.actions)
            assert any(a.event_type == "case.resolved" for a in case.actions)
        finally:
            db.close()
