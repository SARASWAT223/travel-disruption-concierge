from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from app.providers.base import HotelProvider


class MockHotelProvider(HotelProvider):
    def __init__(self) -> None:
        self._adjustments: list[dict] = []

    async def adjust_stay(
        self,
        hotel_id: str,
        check_in: datetime,
        check_out: datetime,
        reason: str,
    ) -> dict:
        result = {
            "hotel_id": hotel_id,
            "confirmation": f"HTL{uuid4().hex[:6].upper()}",
            "check_in": check_in.isoformat(),
            "check_out": check_out.isoformat(),
            "reason": reason,
            "status": "CONFIRMED",
        }
        self._adjustments.append(result)
        return result


mock_hotel_provider = MockHotelProvider()
