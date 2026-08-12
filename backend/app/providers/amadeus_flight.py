from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional
from uuid import uuid4

import httpx

from app.config import settings
from app.providers.base import FlightOption, FlightProvider, FlightStatus
from app.providers.mock_flight import mock_flight_provider

logger = logging.getLogger(__name__)


class AmadeusFlightProvider(FlightProvider):
    """Amadeus Self-Service sandbox adapter with automatic mock fallback."""

    def __init__(self) -> None:
        self._token: Optional[str] = None
        self._token_expires: Optional[datetime] = None
        self._fallback = mock_flight_provider

    async def _get_token(self) -> Optional[str]:
        if not settings.amadeus_enabled:
            return None
        if self._token and self._token_expires and datetime.utcnow() < self._token_expires:
            return self._token
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    f"{settings.amadeus_base_url}/v1/security/oauth2/token",
                    data={
                        "grant_type": "client_credentials",
                        "client_id": settings.amadeus_client_id,
                        "client_secret": settings.amadeus_client_secret,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                self._token = data["access_token"]
                self._token_expires = datetime.utcnow() + timedelta(
                    seconds=int(data.get("expires_in", 1799)) - 60
                )
                return self._token
        except Exception as exc:
            logger.warning("Amadeus auth failed, using mock: %s", exc)
            return None

    async def get_status(self, flight_number: str, departure_date: str) -> FlightStatus:
        # Prefer mock overrides so demo scenarios always work
        override = self._fallback._status_overrides.get(flight_number.upper())
        if override:
            return override

        token = await self._get_token()
        if not token:
            return await self._fallback.get_status(flight_number, departure_date)

        carrier = "".join(c for c in flight_number if c.isalpha())
        number = "".join(c for c in flight_number if c.isdigit())
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    f"{settings.amadeus_base_url}/v2/schedule/flights",
                    params={
                        "carrierCode": carrier,
                        "flightNumber": number,
                        "scheduledDepartureDate": departure_date[:10],
                    },
                    headers={"Authorization": f"Bearer {token}"},
                )
                if resp.status_code != 200:
                    return await self._fallback.get_status(flight_number, departure_date)
                data = resp.json()
                # Sandbox schedule API rarely returns live cancellations; map best-effort
                status = "SCHEDULED"
                delay = 0
                if data.get("data"):
                    points = data["data"][0].get("flightPoints", [])
                    for point in points:
                        dep = point.get("departure", {})
                        if dep.get("timings"):
                            # No reliable delay field in schedule endpoint — keep scheduled
                            pass
                return FlightStatus(flight_number=flight_number.upper(), status=status, delay_minutes=delay)
        except Exception as exc:
            logger.warning("Amadeus status failed, using mock: %s", exc)
            return await self._fallback.get_status(flight_number, departure_date)

    async def search_alternatives(
        self,
        origin: str,
        destination: str,
        departure_date: str,
        cabin: str = "BUSINESS",
        max_results: int = 5,
    ) -> list[FlightOption]:
        token = await self._get_token()
        if not token:
            return await self._fallback.search_alternatives(
                origin, destination, departure_date, cabin, max_results
            )

        cabin_map = {
            "ECONOMY": "ECONOMY",
            "PREMIUM_ECONOMY": "PREMIUM_ECONOMY",
            "BUSINESS": "BUSINESS",
            "FIRST": "FIRST",
        }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    f"{settings.amadeus_base_url}/v2/shopping/flight-offers",
                    params={
                        "originLocationCode": origin,
                        "destinationLocationCode": destination,
                        "departureDate": departure_date[:10],
                        "adults": 1,
                        "travelClass": cabin_map.get(cabin, "BUSINESS"),
                        "max": max_results,
                        "currencyCode": "USD",
                    },
                    headers={"Authorization": f"Bearer {token}"},
                )
                if resp.status_code != 200:
                    logger.warning("Amadeus search %s, falling back to mock", resp.status_code)
                    return await self._fallback.search_alternatives(
                        origin, destination, departure_date, cabin, max_results
                    )
                data = resp.json()
                options: list[FlightOption] = []
                for offer in data.get("data", [])[:max_results]:
                    itinerary = offer["itineraries"][0]
                    segments = itinerary["segments"]
                    first, last = segments[0], segments[-1]
                    price = float(offer["price"]["total"])
                    options.append(
                        FlightOption(
                            id=offer.get("id", f"amd_{uuid4().hex[:8]}"),
                            airline=first["carrierCode"],
                            flight_number=f"{first['carrierCode']}{first['number']}",
                            origin=first["departure"]["iataCode"],
                            destination=last["arrival"]["iataCode"],
                            departure_at=datetime.fromisoformat(
                                first["departure"]["at"].replace("Z", "")
                            ),
                            arrival_at=datetime.fromisoformat(
                                last["arrival"]["at"].replace("Z", "")
                            ),
                            cabin=cabin,
                            price=price,
                            stops=max(0, len(segments) - 1),
                        )
                    )
                if options:
                    return options
        except Exception as exc:
            logger.warning("Amadeus search failed, using mock: %s", exc)

        return await self._fallback.search_alternatives(
            origin, destination, departure_date, cabin, max_results
        )

    async def book(self, option: FlightOption, passenger_name: str) -> dict:
        # Sandbox booking needs full offer + traveler PNR flow; demo uses mock confirmation
        return await self._fallback.book(option, passenger_name)


def get_flight_provider() -> FlightProvider:
    if settings.amadeus_enabled:
        return AmadeusFlightProvider()
    return mock_flight_provider
