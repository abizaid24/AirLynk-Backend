"""Rolling flight-schedule generator.

Root cause of "flights often not available": the old seed only ever ran
ONCE at first startup and populated a fixed 14-day window starting from
that exact moment. As real time moved forward past that window, no new
flights were ever added — so later dates (and eventually every day)
returned empty search results.

This service keeps a rolling window of `days_ahead` days (default 14,
i.e. two full Monday–Sunday weeks) always populated with flights for
every route in SEED_ROUTES. It is:
  - safe to re-run any time (idempotent — only creates what's missing),
  - called once at startup (via init_db.seed_database), and
  - re-run periodically by APScheduler (see app.scheduler) so the window
    keeps sliding forward forever and a client booking on ANY day of the
    week always finds a flight.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.flight import Airport, Flight, FlightClass, PriceHistory
from app.models.seat import Seat
from app.services.pricing_service import PricingService, money
from app.utils.constants import (
    BAGGAGE_ALLOWANCE_KG,
    DEFAULT_SEATS_PER_CLASS,
    FARE_MULTIPLIERS,
    FareClass,
    FlightStatus,
    SeatStatus,
)
from app.utils.logger import logger
from app.utils.seed_data import SEAT_LAYOUTS, SEED_ROUTES

DEFAULT_DAYS_AHEAD = 14  # two full weeks — always covers every weekday at least once


def _build_seats(flight_id: str, fc_id: str, class_type: str, total_seats: int) -> list:
    """Build Seat objects in memory (no DB round-trip) for bulk insert."""
    start_row, columns = SEAT_LAYOUTS.get(class_type, (30, "ABCDEF"))
    seats = []
    seats_created = 0
    row = start_row
    while seats_created < total_seats:
        for col in columns:
            if seats_created >= total_seats:
                break
            seats.append(
                Seat(
                    id=str(uuid4()),
                    flight_id=flight_id,
                    class_id=fc_id,
                    seat_number=f"{row}{col}",
                    row=str(row),
                    column=col,
                    status=SeatStatus.AVAILABLE.value,
                    is_window=col in (columns[0], columns[-1]),
                    is_aisle=(col in ("C", "D") if len(columns) >= 4 else False),
                    is_exit_row=(row in (20, 21)),
                )
            )
            seats_created += 1
        row += 1
    return seats


async def _airport_map(db: AsyncSession) -> dict:
    result = await db.execute(select(Airport))
    return {a.iata_code: a for a in result.scalars().all()}


async def _existing_flight_numbers_for_day(db: AsyncSession, day_start: datetime, day_end: datetime) -> set:
    result = await db.execute(
        select(Flight.flight_number).where(
            and_(Flight.departure_time >= day_start, Flight.departure_time < day_end)
        )
    )
    return {row[0] for row in result.all()}


async def ensure_flights_for_day(db: AsyncSession, day: datetime, airport_map: dict) -> int:
    """Create any route-flights missing for the given calendar day. Returns count created."""
    day_start = day.replace(hour=0, minute=0, second=0, microsecond=0)
    day_end = day_start + timedelta(days=1)
    existing = await _existing_flight_numbers_for_day(db, day_start, day_end)

    now = datetime.now(timezone.utc)
    created = 0

    for idx, (o, d, fno, hours, price, dist, ac) in enumerate(SEED_ROUTES):
        if fno in existing:
            continue
        if o not in airport_map or d not in airport_map:
            continue

        dep = day_start + timedelta(hours=6 + (idx % 10), minutes=(idx * 7) % 60)
        if dep < now:
            # This route's slot for "today" already elapsed. Push it forward, but
            # NEVER past this same day's bucket (day_end) — doing so would give it
            # a departure date that belongs to tomorrow's bucket while still being
            # keyed under today's flight_number existence-check, producing a
            # duplicate flight_number once tomorrow's own generation cycle runs.
            # If there's no room left today, skip it — tomorrow's cycle covers it.
            pushed = now + timedelta(minutes=30 + (idx * 5))
            if pushed >= day_end:
                continue
            dep = pushed
        arr = dep + timedelta(hours=hours)

        origin = airport_map[o]
        dest = airport_map[d]
        carbon = PricingService.estimate_carbon_kg(dist, FareClass.ECONOMY.value)
        flight_id = str(uuid4())

        flight = Flight(
            id=flight_id,
            flight_number=fno,
            airline_code="AL",
            origin_id=origin.id,
            destination_id=dest.id,
            departure_time=dep,
            arrival_time=arr,
            aircraft_type=ac,
            base_price=money(price),
            currency="USD",
            distance_km=dist,
            stops=0 if hours < 8 else 1,
            carbon_kg_per_passenger=carbon,
            status=FlightStatus.SCHEDULED.value,
            gate=f"A{(idx % 12) + 1}",
            terminal=str((idx % 3) + 1),
        )
        db.add(flight)

        days_until_departure = max((dep.date() - now.date()).days, 0)
        for fare_class, multiplier in FARE_MULTIPLIERS.items():
            total = DEFAULT_SEATS_PER_CLASS[fare_class]
            adj_price = PricingService.dynamic_price_adjustment(
                money(price) * Decimal(str(multiplier)),
                available_seats=total,
                total_seats=total,
                days_until_departure=days_until_departure,
            )
            fc_id = str(uuid4())
            fc = FlightClass(
                id=fc_id,
                flight_id=flight_id,
                class_type=fare_class.value,
                total_seats=total,
                available_seats=total,
                price_multiplier=multiplier,
                current_price=adj_price,
                baggage_kg=BAGGAGE_ALLOWANCE_KG[fare_class],
            )
            db.add(fc)
            for h in range(7, 0, -1):
                hist_price = money(float(adj_price) * (0.92 + (h * 0.015)))
                db.add(
                    PriceHistory(
                        id=str(uuid4()),
                        flight_id=flight_id,
                        class_id=fc_id,
                        price=hist_price,
                        currency="USD",
                        recorded_at=now - timedelta(days=h),
                    )
                )
            db.add(
                PriceHistory(
                    id=str(uuid4()),
                    flight_id=flight_id,
                    class_id=fc_id,
                    price=adj_price,
                    currency="USD",
                )
            )
            # Seats generated for EVERY day now (not just first 3, unlike the old seed) —
            # this is what previously caused "seat map empty / can't book" further out.
            for seat in _build_seats(flight_id, fc_id, fare_class.value, total):
                db.add(seat)

        created += 1

    if created:
        await db.flush()
    return created


async def ensure_rolling_schedule(db: AsyncSession, days_ahead: int = DEFAULT_DAYS_AHEAD) -> int:
    """Ensure every route has flights for each of the next `days_ahead` days.

    Idempotent — safe to call on every startup and on a recurring scheduler job.
    """
    airport_map = await _airport_map(db)
    if not airport_map:
        logger.warning("Rolling schedule skipped — no airports seeded yet")
        return 0

    now = datetime.now(timezone.utc)
    total_created = 0
    for day_offset in range(days_ahead):
        day = now + timedelta(days=day_offset)
        total_created += await ensure_flights_for_day(db, day, airport_map)

    await db.commit()
    if total_created:
        logger.info(
            "Rolling schedule: created %d new flight(s) to keep the next %d day(s) covered",
            total_created, days_ahead,
        )
    return total_created
