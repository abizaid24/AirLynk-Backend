"""Seat lock / release endpoints."""
from fastapi import APIRouter

from app.core.dependencies import DbSession, OptionalUser
from app.schemas.seat import SeatLockResponse
from app.schemas.user import MessageResponse
from app.services.seat_lock_service import SeatLockService

router = APIRouter(prefix="/seats", tags=["Seats"])


@router.post("/{seat_id}/lock", response_model=SeatLockResponse)
async def lock_seat(seat_id: str, db: DbSession, user: OptionalUser):
    service = SeatLockService(db)
    seat = await service.lock_seat(seat_id, user_id=user.id if user else None)
    return SeatLockResponse(
        id=seat.id,
        seat_number=seat.seat_number,
        status=seat.status,
        locked_until=seat.locked_until,
        message=f"Seat {seat.seat_number} locked until {seat.locked_until}",
    )


@router.delete("/{seat_id}/lock", response_model=MessageResponse)
async def unlock_seat(seat_id: str, db: DbSession, user: OptionalUser):
    service = SeatLockService(db)
    seat = await service.release_lock(seat_id, user_id=user.id if user else None)
    return MessageResponse(message=f"Seat {seat.seat_number} lock released")
