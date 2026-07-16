"""DB-based seat locking using locked_until timestamp (no Redis)."""
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import NotFoundError, SeatLockError
from app.models.seat import Seat
from app.utils.constants import SeatStatus


class SeatLockService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def lock_seat(
        self,
        seat_id: str,
        user_id: Optional[str] = None,
        minutes: Optional[int] = None,
    ) -> Seat:
        result = await self.db.execute(
            select(Seat).where(Seat.id == seat_id).with_for_update()
        )
        seat = result.scalar_one_or_none()
        if seat is None:
            raise NotFoundError("Seat not found")

        now = datetime.now(timezone.utc)
        # Expire stale lock if needed
        if (
            seat.status == SeatStatus.LOCKED.value
            and seat.locked_until
            and self._as_utc(seat.locked_until) <= now
        ):
            seat.status = SeatStatus.AVAILABLE.value
            seat.locked_until = None
            seat.locked_by_user_id = None

        if seat.status == SeatStatus.BOOKED.value:
            raise SeatLockError("Seat is already booked")
        if seat.status == SeatStatus.BLOCKED.value:
            raise SeatLockError("Seat is blocked")
        if seat.status == SeatStatus.LOCKED.value and seat.locked_by_user_id != user_id:
            raise SeatLockError("Seat is currently locked by another user")

        lock_minutes = minutes or settings.SEAT_LOCK_MINUTES
        seat.status = SeatStatus.LOCKED.value
        seat.locked_until = now + timedelta(minutes=lock_minutes)
        seat.locked_by_user_id = user_id
        await self.db.flush()
        await self.db.refresh(seat)
        return seat

    async def release_lock(
        self, seat_id: str, user_id: Optional[str] = None, force: bool = False
    ) -> Seat:
        result = await self.db.execute(
            select(Seat).where(Seat.id == seat_id).with_for_update()
        )
        seat = result.scalar_one_or_none()
        if seat is None:
            raise NotFoundError("Seat not found")

        if seat.status != SeatStatus.LOCKED.value:
            return seat

        if not force and user_id and seat.locked_by_user_id and seat.locked_by_user_id != user_id:
            raise SeatLockError("You do not own this seat lock")

        seat.status = SeatStatus.AVAILABLE.value
        seat.locked_until = None
        seat.locked_by_user_id = None
        await self.db.flush()
        await self.db.refresh(seat)
        return seat

    async def confirm_booking(self, seat_ids: List[str], user_id: Optional[str] = None) -> None:
        """Mark seats as permanently booked (after payment)."""
        if not seat_ids:
            return
        result = await self.db.execute(
            select(Seat).where(Seat.id.in_(seat_ids)).with_for_update()
        )
        seats = result.scalars().all()
        for seat in seats:
            seat.status = SeatStatus.BOOKED.value
            seat.locked_until = None
            seat.locked_by_user_id = user_id
        await self.db.flush()

    async def release_booked(self, seat_ids: List[str]) -> None:
        """Release seats back to available (on cancel/refund)."""
        if not seat_ids:
            return
        await self.db.execute(
            update(Seat)
            .where(Seat.id.in_(seat_ids))
            .values(
                status=SeatStatus.AVAILABLE.value,
                locked_until=None,
                locked_by_user_id=None,
            )
        )
        await self.db.flush()

    async def cleanup_expired_locks(self) -> int:
        """Scheduled job: free seats whose locked_until has passed."""
        now = datetime.now(timezone.utc)
        result = await self.db.execute(
            update(Seat)
            .where(
                and_(
                    Seat.status == SeatStatus.LOCKED.value,
                    Seat.locked_until.is_not(None),
                    Seat.locked_until <= now,
                )
            )
            .values(
                status=SeatStatus.AVAILABLE.value,
                locked_until=None,
                locked_by_user_id=None,
            )
            .returning(Seat.id)
        )
        rows = result.fetchall()
        await self.db.flush()
        return len(rows)

    async def get_seat_map(self, flight_id: str) -> List[Seat]:
        result = await self.db.execute(
            select(Seat).where(Seat.flight_id == flight_id).order_by(Seat.row, Seat.column)
        )
        return list(result.scalars().all())

    def _as_utc(self, dt: datetime) -> datetime:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt
