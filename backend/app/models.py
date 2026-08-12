from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

DATABASE_URL = "sqlite:///./waypoint.db"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


class DisruptionType(str, Enum):
    CANCELLED = "CANCELLED"
    MISSED_CONNECTION = "MISSED_CONNECTION"
    DELAY = "DELAY"
    DIVERSION = "DIVERSION"


class CaseStatus(str, Enum):
    OPEN = "OPEN"
    EVALUATING = "EVALUATING"
    REBOOKING = "REBOOKING"
    RESOLVED = "RESOLVED"
    NEEDS_APPROVAL = "NEEDS_APPROVAL"


class SegmentStatus(str, Enum):
    SCHEDULED = "SCHEDULED"
    DELAYED = "DELAYED"
    CANCELLED = "CANCELLED"
    DIVERTED = "DIVERTED"
    COMPLETED = "COMPLETED"
    REBOOKED = "REBOOKED"


class Member(Base):
    __tablename__ = "members"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    email: Mapped[str] = mapped_column(String)
    phone: Mapped[str] = mapped_column(String)
    card_tier: Mapped[str] = mapped_column(String, default="Platinum")

    itineraries: Mapped[list[Itinerary]] = relationship(back_populates="member")


class Itinerary(Base):
    __tablename__ = "itineraries"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    member_id: Mapped[str] = mapped_column(ForeignKey("members.id"))
    title: Mapped[str] = mapped_column(String)
    origin: Mapped[str] = mapped_column(String)
    destination: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    member: Mapped[Member] = relationship(back_populates="itineraries")
    segments: Mapped[list[FlightSegment]] = relationship(
        back_populates="itinerary", cascade="all, delete-orphan"
    )
    hotel: Mapped[Optional[HotelBooking]] = relationship(
        back_populates="itinerary", uselist=False, cascade="all, delete-orphan"
    )
    cases: Mapped[list[DisruptionCase]] = relationship(back_populates="itinerary")


class FlightSegment(Base):
    __tablename__ = "flight_segments"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    itinerary_id: Mapped[str] = mapped_column(ForeignKey("itineraries.id"))
    sequence: Mapped[int] = mapped_column(Integer)
    airline: Mapped[str] = mapped_column(String)
    flight_number: Mapped[str] = mapped_column(String)
    origin: Mapped[str] = mapped_column(String)
    destination: Mapped[str] = mapped_column(String)
    departure_at: Mapped[datetime] = mapped_column(DateTime)
    arrival_at: Mapped[datetime] = mapped_column(DateTime)
    cabin: Mapped[str] = mapped_column(String, default="BUSINESS")
    status: Mapped[str] = mapped_column(String, default=SegmentStatus.SCHEDULED.value)
    delay_minutes: Mapped[int] = mapped_column(Integer, default=0)
    fare: Mapped[float] = mapped_column(Float, default=0.0)
    confirmation: Mapped[str] = mapped_column(String, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    itinerary: Mapped[Itinerary] = relationship(back_populates="segments")


class HotelBooking(Base):
    __tablename__ = "hotel_bookings"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    itinerary_id: Mapped[str] = mapped_column(ForeignKey("itineraries.id"))
    name: Mapped[str] = mapped_column(String)
    city: Mapped[str] = mapped_column(String)
    check_in: Mapped[datetime] = mapped_column(DateTime)
    check_out: Mapped[datetime] = mapped_column(DateTime)
    confirmation: Mapped[str] = mapped_column(String)
    nightly_rate: Mapped[float] = mapped_column(Float, default=320.0)
    notes: Mapped[str] = mapped_column(Text, default="")

    itinerary: Mapped[Itinerary] = relationship(back_populates="hotel")


class DisruptionCase(Base):
    __tablename__ = "disruption_cases"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    itinerary_id: Mapped[str] = mapped_column(ForeignKey("itineraries.id"))
    disruption_type: Mapped[str] = mapped_column(String)
    severity: Mapped[str] = mapped_column(String, default="HIGH")
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String, default=CaseStatus.OPEN.value)
    affected_segment_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    selected_option_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    detected_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    detection_latency_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    itinerary: Mapped[Itinerary] = relationship(back_populates="cases")
    actions: Mapped[list[AgentAction]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )
    notifications: Mapped[list[Notification]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )


class AgentAction(Base):
    __tablename__ = "agent_actions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("disruption_cases.id"))
    event_type: Mapped[str] = mapped_column(String)
    message: Mapped[str] = mapped_column(Text)
    payload_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    case: Mapped[DisruptionCase] = relationship(back_populates="actions")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("disruption_cases.id"), nullable=True
    )
    member_id: Mapped[str] = mapped_column(String)
    channel: Mapped[str] = mapped_column(String)  # app | email | sms
    title: Mapped[str] = mapped_column(String)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    case: Mapped[Optional[DisruptionCase]] = relationship(back_populates="notifications")


class MetricEvent(Base):
    __tablename__ = "metric_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String)
    value: Mapped[float] = mapped_column(Float)
    labels_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
