"""APScheduler in-process jobs: seat-lock cleanup and price-alert checks."""
from datetime import datetime, timezone
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import and_, select
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.database.connection import AsyncSessionLocal, init_engine
from app.models.flight import Airport, Flight, FlightClass
from app.models.notification import Notification
from app.models.price_alert import PriceAlert
from app.models.user import User
from app.services.email_service import EmailService
from app.services.flight_schedule_service import (
    DEFAULT_DAYS_AHEAD,
    ensure_rolling_schedule,
)
from app.services.seat_lock_service import SeatLockService
from app.utils.constants import NotificationType
from app.utils.logger import logger

scheduler: Optional[AsyncIOScheduler] = None


async def job_cleanup_seat_locks() -> None:
    if AsyncSessionLocal is None:
        init_engine()
    assert AsyncSessionLocal is not None
    async with AsyncSessionLocal() as session:
        try:
            service = SeatLockService(session)
            count = await service.cleanup_expired_locks()
            await session.commit()
            if count:
                logger.info("Seat-lock cleanup: released %s seats", count)
        except Exception as e:
            await session.rollback()
            logger.error("Seat-lock cleanup failed: %s", e)


async def job_check_price_alerts() -> None:
    if AsyncSessionLocal is None:
        init_engine()
    assert AsyncSessionLocal is not None
    async with AsyncSessionLocal() as session:
        try:
            result = await session.execute(
                select(PriceAlert)
                .options(selectinload(PriceAlert.user))
                .where(PriceAlert.is_active.is_(True))
            )
            alerts = list(result.scalars().all())
            now = datetime.now(timezone.utc)
            notified = 0

            for alert in alerts:
                # Resolve airports
                origin = (
                    await session.execute(
                        select(Airport).where(Airport.iata_code == alert.origin_code)
                    )
                ).scalar_one_or_none()
                dest = (
                    await session.execute(
                        select(Airport).where(Airport.iata_code == alert.destination_code)
                    )
                ).scalar_one_or_none()
                if not origin or not dest:
                    alert.last_checked_at = now
                    continue

                q = (
                    select(FlightClass)
                    .join(Flight, FlightClass.flight_id == Flight.id)
                    .where(
                        and_(
                            Flight.origin_id == origin.id,
                            Flight.destination_id == dest.id,
                            Flight.is_active.is_(True),
                            Flight.departure_time >= now,
                        )
                    )
                    .order_by(FlightClass.current_price.asc())
                    .limit(1)
                )
                if alert.class_type:
                    q = q.where(FlightClass.class_type == alert.class_type)

                lowest_fc = (await session.execute(q)).scalar_one_or_none()
                alert.last_checked_at = now
                if not lowest_fc:
                    continue

                alert.last_lowest_price = lowest_fc.current_price
                if lowest_fc.current_price <= alert.target_price:
                    # Avoid spamming: only notify once per 24h
                    if alert.last_notified_at:
                        delta = now - (
                            alert.last_notified_at
                            if alert.last_notified_at.tzinfo
                            else alert.last_notified_at.replace(tzinfo=timezone.utc)
                        )
                        if delta.total_seconds() < 86400:
                            continue

                    route = f"{alert.origin_code}-{alert.destination_code}"
                    price_str = f"{alert.currency} {lowest_fc.current_price}"
                    target_str = f"{alert.currency} {alert.target_price}"
                    if alert.user:
                        session.add(
                            Notification(
                                user_id=alert.user_id,
                                type=NotificationType.PRICE_ALERT.value,
                                title=f"Price drop on {route}",
                                message=f"Fares dropped to {price_str} (target {target_str}).",
                                link=f"/flights?origin={alert.origin_code}&destination={alert.destination_code}",
                            )
                        )
                        EmailService.price_alert_email(
                            alert.user.email, route, price_str, target_str
                        )
                    alert.last_notified_at = now
                    notified += 1

            await session.commit()
            if notified:
                logger.info("Price alerts: notified %s users", notified)
        except Exception as e:
            await session.rollback()
            logger.error("Price alert job failed: %s", e)


async def job_rolling_flight_schedule() -> None:
    """Keep a rolling `DEFAULT_DAYS_AHEAD`-day window of flights populated for
    every route, every day of the week, forever — no matter how long the app
    has been running without a restart. This is what guarantees a client can
    always find a flight on whichever date they pick."""
    if AsyncSessionLocal is None:
        init_engine()
    assert AsyncSessionLocal is not None
    async with AsyncSessionLocal() as session:
        try:
            created = await ensure_rolling_schedule(session, days_ahead=DEFAULT_DAYS_AHEAD)
            if created:
                logger.info("Rolling flight schedule job: created %s new flight(s)", created)
        except Exception as e:
            await session.rollback()
            logger.error("Rolling flight schedule job failed: %s", e)


def start_scheduler() -> AsyncIOScheduler:
    global scheduler
    if scheduler is not None:
        return scheduler

    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        job_cleanup_seat_locks,
        trigger=IntervalTrigger(minutes=2),
        id="seat_lock_cleanup",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        job_check_price_alerts,
        trigger=IntervalTrigger(minutes=15),
        id="price_alert_check",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        job_rolling_flight_schedule,
        trigger=IntervalTrigger(hours=6),
        id="rolling_flight_schedule",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.start()
    logger.info(
        "APScheduler started (seat locks every 2m, price alerts every 15m, "
        "rolling flight schedule every 6h)"
    )
    return scheduler


def stop_scheduler() -> None:
    global scheduler
    if scheduler is not None:
        scheduler.shutdown(wait=False)
        scheduler = None
        logger.info("APScheduler stopped")
