"""Order (unified trip), Booking, and BookingPassenger models."""
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, List, Optional
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base
from app.utils.constants import BookingStatus, OrderStatus

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.flight import Flight, FlightClass
    from app.models.seat import Seat
    from app.models.ancillary import AncillaryService
    from app.models.payment import Payment


class Order(Base):
    """
    Unified trip/order record — differentiator.
    Flight, seats, baggage, and ancillary services share one order_id
    (inspired by Lufthansa Group–Amadeus Order ID initiative).
    """

    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    guest_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    guest_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    order_reference: Mapped[str] = mapped_column(
        String(20), unique=True, index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(30), default=OrderStatus.DRAFT.value, nullable=False, index=True
    )
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, nullable=False)
    taxes: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, nullable=False)
    fees: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, nullable=False)
    discount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    loyalty_points_earned: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    loyalty_points_redeemed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    carbon_kg_total: Mapped[Optional[float]] = mapped_column(nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cancellation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user: Mapped[Optional["User"]] = relationship("User", back_populates="orders")
    bookings: Mapped[List["Booking"]] = relationship(
        "Booking", back_populates="order", cascade="all, delete-orphan"
    )
    ancillary_services: Mapped[List["AncillaryService"]] = relationship(
        "AncillaryService", back_populates="order", cascade="all, delete-orphan"
    )
    payments: Mapped[List["Payment"]] = relationship(
        "Payment", back_populates="order", cascade="all, delete-orphan"
    )


class Booking(Base):
    """Flight-leg-level booking within an order."""

    __tablename__ = "bookings"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    order_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    flight_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("flights.id"), nullable=False, index=True
    )
    class_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("flight_classes.id"), nullable=False
    )
    pnr_code: Mapped[str] = mapped_column(String(10), unique=True, index=True, nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), default=BookingStatus.PENDING.value, nullable=False, index=True
    )
    fare_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, nullable=False)
    passenger_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    order: Mapped["Order"] = relationship("Order", back_populates="bookings")
    flight: Mapped["Flight"] = relationship("Flight", back_populates="bookings")
    flight_class: Mapped["FlightClass"] = relationship("FlightClass")
    passengers: Mapped[List["BookingPassenger"]] = relationship(
        "BookingPassenger", back_populates="booking", cascade="all, delete-orphan"
    )


class BookingPassenger(Base):
    __tablename__ = "booking_passengers"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    booking_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("bookings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    passport_no: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    dob: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    nationality: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    passenger_type: Mapped[str] = mapped_column(String(20), default="adult", nullable=False)
    seat_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("seats.id", ondelete="SET NULL"), nullable=True
    )
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    booking: Mapped["Booking"] = relationship("Booking", back_populates="passengers")
    seat: Mapped[Optional["Seat"]] = relationship("Seat", back_populates="passenger")
