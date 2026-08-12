from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class MemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    email: str
    phone: str
    card_tier: str


class FlightSegmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    sequence: int
    airline: str
    flight_number: str
    origin: str
    destination: str
    departure_at: datetime
    arrival_at: datetime
    cabin: str
    status: str
    delay_minutes: int
    fare: float
    confirmation: str
    is_active: bool


class HotelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    check_in: datetime
    check_out: datetime
    confirmation: str
    nightly_rate: float
    notes: str


class ItineraryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    origin: str
    destination: str
    status: str
    segments: list[FlightSegmentOut]
    hotel: Optional[HotelOut] = None


class AgentActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: str
    message: str
    payload_json: Optional[str] = None
    created_at: datetime


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    channel: str
    title: str
    body: str
    created_at: datetime
    case_id: Optional[str] = None


class CaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    itinerary_id: str
    disruption_type: str
    severity: str
    reason: str
    status: str
    affected_segment_id: Optional[str] = None
    selected_option_json: Optional[str] = None
    detected_at: datetime
    resolved_at: Optional[datetime] = None
    detection_latency_ms: Optional[int] = None
    actions: list[AgentActionOut] = []
    notifications: list[NotificationOut] = []


class ScenarioOut(BaseModel):
    id: str
    title: str
    description: str
    flight_number: str


class MetricsOut(BaseModel):
    detection_latency_ms_avg: Optional[float] = None
    rebook_success_rate: Optional[float] = None
    steps_to_confirm_avg: Optional[float] = None
    totals: dict[str, Any] = {}


class MessageOut(BaseModel):
    message: str
    detail: dict[str, Any] | None = None
