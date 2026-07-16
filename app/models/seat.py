"""Seat inventory with DB-based locking (locked_until)."""
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base
from app.utils.constants import SeatStatus

if TYPE_CHECKING:
    from app.models.flight import Flight, FlightClass
    from app.models.order import BookingPassenger


class Seat(Base):
    __tablename__ = "seats"
    __table_args__ = (
        UniqueConstraint("flight_id", "seat_number", name="uq_flight_seat_number"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    flight_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("flights.id", ondelete="CASCADE"), nullable=False, index=True
    )
    class_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("flight_classes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    seat_number: Mapped[str] = mapped_column(String(5), nullable=False)  # e.g. 12A
    row: Mapped[str] = mapped_column(String(5), nullable=False)
    column: Mapped[str] = mapped_column(String(2), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default=SeatStatus.AVAILABLE.value, nullable=False, index=True
    )
    locked_until: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    locked_by_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), nullable=True, index=True
    )
    is_window: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_aisle: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_exit_row: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    flight: Mapped["Flight"] = relationship("Flight", back_populates="seats")
    flight_class: Mapped["FlightClass"] = relationship("FlightClass", back_populates="seats")
    passenger: Mapped[Optional["BookingPassenger"]] = relationship(
        "BookingPassenger", back_populates="seat", uselist=False
    )

    def is_locked(self, now: Optional[datetime] = None) -> bool:
        now = now or datetime.now(timezone.utc)
        if self.status == SeatStatus.BOOKED.value:
            return True
        if self.status == SeatStatus.LOCKED.value and self.locked_until:
            locked_until = self.locked_until
            if locked_until.tzinfo is None:
                locked_until = locked_until.replace(tzinfo=timezone.utc)
            return locked_until > now
        return False

    def is_available(self, now: Optional[datetime] = None) -> bool:
        now = now or datetime.now(timezone.utc)
        if self.status == SeatStatus.BLOCKED.value:
            return False
        if self.status == SeatStatus.BOOKED.value:
            return False
        if self.status == SeatStatus.LOCKED.value:
            return not self.is_locked(now)
        return self.status == SeatStatus.AVAILABLE.value
