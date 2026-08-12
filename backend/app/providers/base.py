from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class FlightOption:
    id: str
    airline: str
    flight_number: str
    origin: str
    destination: str
    departure_at: datetime
    arrival_at: datetime
    cabin: str
    price: float
    stops: int = 0
    layover_minutes: int = 0
    alliance: str = ""
    score: float = 0.0
    within_policy: bool = True
    score_breakdown: dict = field(default_factory=dict)


@dataclass
class FlightStatus:
    flight_number: str
    status: str
    delay_minutes: int = 0
    diverted_to: Optional[str] = None
    gate: Optional[str] = None


class FlightProvider(ABC):
    @abstractmethod
    async def get_status(self, flight_number: str, departure_date: str) -> FlightStatus:
        raise NotImplementedError

    @abstractmethod
    async def search_alternatives(
        self,
        origin: str,
        destination: str,
        departure_date: str,
        cabin: str = "BUSINESS",
        max_results: int = 5,
    ) -> list[FlightOption]:
        raise NotImplementedError

    @abstractmethod
    async def book(self, option: FlightOption, passenger_name: str) -> dict:
        raise NotImplementedError


class HotelProvider(ABC):
    @abstractmethod
    async def adjust_stay(
        self,
        hotel_id: str,
        check_in: datetime,
        check_out: datetime,
        reason: str,
    ) -> dict:
        raise NotImplementedError
