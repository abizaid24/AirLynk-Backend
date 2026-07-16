"""Seat lock schemas."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class SeatLockRequest(BaseModel):
    """Optional body for lock — user is taken from JWT if present."""

    pass


class SeatLockResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    seat_number: str
    status: str
    locked_until: Optional[datetime] = None
    message: str = "Seat locked successfully"


class SeatResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    flight_id: str
    class_id: str
    seat_number: str
    row: str
    column: str
    status: str
    locked_until: Optional[datetime] = None
    is_window: bool
    is_aisle: bool
    is_exit_row: bool
