"""Airport, Flight, FlightClass, and PriceHistory models."""
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, List, Optional
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base
from app.utils.constants import FareClass, FlightStatus

if TYPE_CHECKING:
    from app.models.seat import Seat
    from app.models.order import Booking
    from app.models.review import Review


class Airport(Base):
    __tablename__ = "airports"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    iata_code: Mapped[str] = mapped_column(String(3), unique=True, index=True, nullable=False)
    icao_code: Mapped[Optional[str]] = mapped_column(String(4), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    country: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    timezone: Mapped[str] = mapped_column(String(50), default="UTC", nullable=False)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    origin_flights: Mapped[List["Flight"]] = relationship(
        "Flight",
        foreign_keys="Flight.origin_id",
        back_populates="origin",
    )
    destination_flights: Mapped[List["Flight"]] = relationship(
        "Flight",
        foreign_keys="Flight.destination_id",
        back_populates="destination",
    )


class Flight(Base):
    __tablename__ = "flights"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    flight_number: Mapped[str] = mapped_column(String(10), index=True, nullable=False)
    airline_code: Mapped[str] = mapped_column(String(3), default="AL", nullable=False)
    origin_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("airports.id"), nullable=False, index=True
    )
    destination_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("airports.id"), nullable=False, index=True
    )
    departure_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    arrival_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    aircraft_type: Mapped[str] = mapped_column(String(50), default="A320", nullable=False)
    base_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default=FlightStatus.SCHEDULED.value, nullable=False, index=True
    )
    distance_km: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    stops: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    gate: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    terminal: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    carbon_kg_per_passenger: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    origin: Mapped["Airport"] = relationship(
        "Airport", foreign_keys=[origin_id], back_populates="origin_flights"
    )
    destination: Mapped["Airport"] = relationship(
        "Airport", foreign_keys=[destination_id], back_populates="destination_flights"
    )
    classes: Mapped[List["FlightClass"]] = relationship(
        "FlightClass", back_populates="flight", cascade="all, delete-orphan"
    )
    seats: Mapped[List["Seat"]] = relationship(
        "Seat", back_populates="flight", cascade="all, delete-orphan"
    )
    bookings: Mapped[List["Booking"]] = relationship("Booking", back_populates="flight")
    reviews: Mapped[List["Review"]] = relationship("Review", back_populates="flight")
    price_history: Mapped[List["PriceHistory"]] = relationship(
        "PriceHistory", back_populates="flight", cascade="all, delete-orphan"
    )

    @property
    def duration_minutes(self) -> int:
        if self.arrival_time and self.departure_time:
            delta = self.arrival_time - self.departure_time
            return int(delta.total_seconds() // 60)
        return 0


class FlightClass(Base):
    __tablename__ = "flight_classes"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    flight_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("flights.id", ondelete="CASCADE"), nullable=False, index=True
    )
    class_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    total_seats: Mapped[int] = mapped_column(Integer, nullable=False)
    available_seats: Mapped[int] = mapped_column(Integer, nullable=False)
    price_multiplier: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    current_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    baggage_kg: Mapped[int] = mapped_column(Integer, default=23, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    flight: Mapped["Flight"] = relationship("Flight", back_populates="classes")
    seats: Mapped[List["Seat"]] = relationship("Seat", back_populates="flight_class")
    price_history: Mapped[List["PriceHistory"]] = relationship(
        "PriceHistory", back_populates="flight_class"
    )


class PriceHistory(Base):
    __tablename__ = "price_history"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    flight_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("flights.id", ondelete="CASCADE"), nullable=False, index=True
    )
    class_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("flight_classes.id", ondelete="SET NULL"), nullable=True
    )
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    flight: Mapped["Flight"] = relationship("Flight", back_populates="price_history")
    flight_class: Mapped[Optional["FlightClass"]] = relationship(
        "FlightClass", back_populates="price_history"
    )
