"""Database initialization and seed data (airports, flights, admin)."""
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.database import connection as db_connection
from app.database.connection import Base, init_engine
from app.models import *  # noqa: F401,F403 — register models on metadata
from app.models.flight import Airport, Flight
from app.models.user import User
from app.services.flight_schedule_service import (
    DEFAULT_DAYS_AHEAD,
    ensure_rolling_schedule,
)
from app.utils.constants import UserRole
from app.utils.logger import logger
# Single source of truth for demo airports/routes/seat layout — shared with
# the rolling schedule generator so the two never drift out of sync.
from app.utils.seed_data import SEED_AIRPORTS


async def create_tables() -> None:
    if db_connection.engine is None:
        init_engine()
    assert db_connection.engine is not None
    async with db_connection.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables created / verified")


async def seed_database(force: bool = False) -> None:
    if db_connection.AsyncSessionLocal is None:
        init_engine()
    assert db_connection.AsyncSessionLocal is not None

    async with db_connection.AsyncSessionLocal() as db:
        # Check airports
        count = (await db.execute(select(Airport).limit(1))).scalar_one_or_none()
        if count and not force:
            logger.info("Seed skipped — data already present")
            # Still ensure admin exists
            await _ensure_admin(db)
            await db.commit()
            # IMPORTANT: even when the one-time seed is skipped (normal case on
            # every restart after the first run), top up the rolling schedule.
            # This is what actually keeps flights available on every day of the
            # week going forward — without this call the app only ever had the
            # flights from the very first seed and ran out as days passed.
            created = await ensure_rolling_schedule(db, days_ahead=DEFAULT_DAYS_AHEAD)
            logger.info("Rolling schedule check on startup: %d flight(s) topped up", created)
            return

        logger.info("Seeding airports…")
        # Check which airports already exist in a single round-trip
        existing_airports = (await db.execute(select(Airport))).scalars().all()
        airport_map = {a.iata_code: a for a in existing_airports}
        new_airports = []
        for a in SEED_AIRPORTS:
            if a["iata_code"] in airport_map:
                continue
            ap = Airport(id=str(uuid4()), **a)
            new_airports.append(ap)
            airport_map[a["iata_code"]] = ap
        if new_airports:
            db.add_all(new_airports)
            await db.flush()  # one round-trip to persist all airports & assign timestamps

        await _ensure_admin(db)

        # Flights: fully delegated to the rolling-schedule generator (single
        # source of truth — see app.services.flight_schedule_service). This is
        # what actually fixes "flights often not available": instead of a
        # one-time static batch that goes stale, every startup (and every
        # scheduled run — see app.scheduler) tops up a rolling window so a
        # client booking on ANY day of the week always finds a flight.
        flight_exists = (
            await db.execute(select(Flight).limit(1))
        ).scalar_one_or_none()
        if flight_exists and not force:
            await db.commit()
            logger.info("Flights already seeded — topping up rolling window")
            await ensure_rolling_schedule(db, days_ahead=DEFAULT_DAYS_AHEAD)
            return

        logger.info("Seeding rolling flight schedule (%d day window)…", DEFAULT_DAYS_AHEAD)
        created = await ensure_rolling_schedule(db, days_ahead=DEFAULT_DAYS_AHEAD)
        logger.info("Seed completed successfully — %d flight(s) created", created)


async def _ensure_admin(db: AsyncSession) -> User:
    admin_email = "admin@airlynk.demo"
    result = await db.execute(select(User).where(User.email == admin_email))
    admin = result.scalar_one_or_none()
    if admin:
        return admin
    admin = User(
        full_name="AirLynk Admin",
        email=admin_email,
        hashed_password=hash_password("Admin@12345"),
        role=UserRole.ADMIN.value,
        is_verified=True,
        is_active=True,
        loyalty_points=50000,
        loyalty_tier="platinum",
    )
    db.add(admin)

    demo = (
        await db.execute(select(User).where(User.email == "demo@airlynk.demo"))
    ).scalar_one_or_none()
    if not demo:
        demo = User(
            full_name="Demo Traveler",
            email="demo@airlynk.demo",
            hashed_password=hash_password("Demo@12345"),
            role=UserRole.USER.value,
            is_verified=True,
            is_active=True,
            loyalty_points=2500,
            loyalty_tier="bronze",
            phone="+923001234567",
        )
        db.add(demo)
    await db.flush()
    logger.info("Admin user ready: %s / Admin@12345", admin_email)
    return admin
