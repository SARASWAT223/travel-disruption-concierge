from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional
from uuid import uuid4

from app.providers.base import FlightOption, FlightProvider, FlightStatus


class MockFlightProvider(FlightProvider):
    """Deterministic provider for offline / hackathon demos."""

    def __init__(self) -> None:
        self._status_overrides: dict[str, FlightStatus] = {}
        self._bookings: list[dict] = []

    def inject_status(self, flight_number: str, status: FlightStatus) -> None:
        self._status_overrides[flight_number.upper()] = status

    def clear_overrides(self) -> None:
        self._status_overrides.clear()

    async def get_status(self, flight_number: str, departure_date: str) -> FlightStatus:
        key = flight_number.upper()
        if key in self._status_overrides:
            return self._status_overrides[key]
        return FlightStatus(flight_number=key, status="SCHEDULED", delay_minutes=0)

    async def search_alternatives(
        self,
        origin: str,
        destination: str,
        departure_date: str,
        cabin: str = "BUSINESS",
        max_results: int = 5,
    ) -> list[FlightOption]:
        # Parse departure date loosely; fallback to "now + 4h"
        try:
            base = datetime.fromisoformat(departure_date.replace("Z", ""))
        except ValueError:
            base = datetime.utcnow() + timedelta(hours=4)

        options = [
            FlightOption(
                id=f"opt_{uuid4().hex[:8]}",
                airline="British Airways",
                flight_number="BA178",
                origin=origin,
                destination=destination,
                departure_at=base + timedelta(hours=2),
                arrival_at=base + timedelta(hours=9),
                cabin=cabin,
                price=2140.0,
                stops=0,
                alliance="oneworld",
            ),
            FlightOption(
                id=f"opt_{uuid4().hex[:8]}",
                airline="Delta",
                flight_number="DL4",
                origin=origin,
                destination="CDG" if destination == "CDG" else destination,
                departure_at=base + timedelta(hours=3, minutes=30),
                arrival_at=base + timedelta(hours=11),
                cabin=cabin,
                price=1895.0,
                stops=0,
                alliance="SkyTeam",
            ),
            FlightOption(
                id=f"opt_{uuid4().hex[:8]}",
                airline="Air France",
                flight_number="AF7",
                origin=origin,
                destination=destination,
                departure_at=base + timedelta(hours=5),
                arrival_at=base + timedelta(hours=14),
                cabin=cabin,
                price=1620.0,
                stops=1,
                layover_minutes=95,
                alliance="SkyTeam",
            ),
            FlightOption(
                id=f"opt_{uuid4().hex[:8]}",
                airline="United",
                flight_number="UA14",
                origin=origin,
                destination=destination,
                departure_at=base + timedelta(hours=1),
                arrival_at=base + timedelta(hours=12),
                cabin="PREMIUM_ECONOMY",
                price=980.0,
                stops=1,
                layover_minutes=180,
                alliance="Star Alliance",
            ),
            FlightOption(
                id=f"opt_{uuid4().hex[:8]}",
                airline="American",
                flight_number="AA100",
                origin=origin,
                destination=destination,
                departure_at=base + timedelta(hours=6),
                arrival_at=base + timedelta(hours=15, minutes=30),
                cabin=cabin,
                price=2780.0,
                stops=0,
                alliance="oneworld",
            ),
        ]
        return options[:max_results]

    async def book(self, option: FlightOption, passenger_name: str) -> dict:
        confirmation = f"WP{uuid4().hex[:6].upper()}"
        record = {
            "confirmation": confirmation,
            "flight_number": option.flight_number,
            "airline": option.airline,
            "passenger": passenger_name,
            "price": option.price,
            "departure_at": option.departure_at.isoformat(),
            "arrival_at": option.arrival_at.isoformat(),
            "origin": option.origin,
            "destination": option.destination,
            "cabin": option.cabin,
        }
        self._bookings.append(record)
        return record


# Shared singleton used by monitor + scenarios
mock_flight_provider = MockFlightProvider()
