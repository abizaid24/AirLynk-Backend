"""Flight search, detail, seat map, price history, admin CRUD."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from math import ceil
from typing import List, Optional, Tuple

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import NotFoundError, ValidationError
from app.models.flight import Airport, Flight, FlightClass, PriceHistory
from app.models.review import Review
from app.models.seat import Seat
from app.schemas.flight import FlightCreate, FlightUpdate
from app.services.pricing_service import PricingService, money
from app.utils.constants import (
    BAGGAGE_ALLOWANCE_KG,
    DEFAULT_SEATS_PER_CLASS,
    FARE_MULTIPLIERS,
    FareClass,
    FlightStatus,
    SeatStatus,
)


class FlightService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def search(
        self,
        origin: str,
        destination: str,
        date: Optional[str] = None,
        flexible_days: int = 0,
        class_type: Optional[str] = None,
        passengers: int = 1,
        max_stops: Optional[int] = None,
        max_price: Optional[float] = None,
        sort_by: str = "price",
        sort_order: str = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[Flight], int]:
        origin = origin.upper()
        destination = destination.upper()

        origin_airport = await self._airport_by_iata(origin)
        dest_airport = await self._airport_by_iata(destination)

        filters = [
            Flight.origin_id == origin_airport.id,
            Flight.destination_id == dest_airport.id,
            Flight.is_active.is_(True),
            Flight.status != FlightStatus.CANCELLED.value,
        ]

        if date:
            try:
                day = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            except ValueError:
                raise ValidationError("date must be YYYY-MM-DD")
            start = day - timedelta(days=flexible_days)
            end = day + timedelta(days=flexible_days + 1)
            filters.append(Flight.departure_time >= start)
            filters.append(Flight.departure_time < end)
        else:
            filters.append(Flight.departure_time >= datetime.now(timezone.utc))

        if max_stops is not None:
            filters.append(Flight.stops <= max_stops)

        query = (
            select(Flight)
            .options(
                selectinload(Flight.origin),
                selectinload(Flight.destination),
                selectinload(Flight.classes),
            )
            .where(and_(*filters))
        )

        count_q = select(func.count()).select_from(Flight).where(and_(*filters))
        total = (await self.db.execute(count_q)).scalar() or 0

        # Sorting
        if sort_by == "duration":
            # Approximate via departure/arrival difference not sortable easily — use departure
            order_col = Flight.departure_time
        elif sort_by == "departure":
            order_col = Flight.departure_time
        else:
            order_col = Flight.base_price

        if sort_order == "desc":
            query = query.order_by(order_col.desc())
        else:
            query = query.order_by(order_col.asc())

        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        flights = list(result.scalars().unique().all())

        # Optional post-filter by class availability / max price
        if class_type or max_price is not None:
            filtered = []
            for f in flights:
                classes = f.classes
                if class_type:
                    classes = [c for c in classes if c.class_type == class_type and c.available_seats >= passengers]
                    if not classes:
                        continue
                if max_price is not None:
                    prices = [float(c.current_price) for c in (classes or f.classes)]
                    if not prices or min(prices) > max_price:
                        continue
                filtered.append(f)
            flights = filtered

        return flights, total

    async def recommend_within_budget(
        self,
        budget: float,
        origin: Optional[str] = None,
        destination: Optional[str] = None,
        class_type: Optional[str] = None,
        limit: int = 6,
    ) -> dict:
        """Budget-aware recommendations across the real flight inventory.

        Looks at everything currently bookable (any route if origin/destination
        aren't given), ranks by price, and returns a diverse set of ideas —
        one best option per distinct route/class — instead of just the single
        cheapest row. Also surfaces "stretch" options up to ~15% over budget so
        the assistant can say "a bit more gets you Business" instead of just
        returning nothing when nobody hits the number exactly.
        """
        now = datetime.now(timezone.utc)
        stretch_ceiling = Decimal(str(budget)) * Decimal("1.15")

        filters = [
            Flight.is_active.is_(True),
            Flight.status != FlightStatus.CANCELLED.value,
            Flight.departure_time >= now,
            FlightClass.available_seats > 0,
            FlightClass.current_price <= stretch_ceiling,
        ]
        if class_type:
            filters.append(FlightClass.class_type == class_type)

        query = (
            select(Flight, FlightClass)
            .join(FlightClass, FlightClass.flight_id == Flight.id)
            .options(selectinload(Flight.origin), selectinload(Flight.destination))
            .where(and_(*filters))
        )

        if origin:
            origin_airport = await self._airport_by_iata(origin.upper())
            query = query.where(Flight.origin_id == origin_airport.id)
        if destination:
            dest_airport = await self._airport_by_iata(destination.upper())
            query = query.where(Flight.destination_id == dest_airport.id)

        query = query.order_by(FlightClass.current_price.asc()).limit(200)
        rows = (await self.db.execute(query)).unique().all()

        seen_routes: set = set()
        within_budget: List[dict] = []
        stretch: List[dict] = []

        for flight, fc in rows:
            route_key = (flight.origin.iata_code, flight.destination.iata_code, fc.class_type)
            if route_key in seen_routes:
                continue
            seen_routes.add(route_key)

            price = float(fc.current_price)
            item = {
                "flight_number": flight.flight_number,
                "origin": flight.origin.iata_code,
                "origin_city": flight.origin.city,
                "destination": flight.destination.iata_code,
                "destination_city": flight.destination.city,
                "departure": flight.departure_time.isoformat(),
                "class_type": fc.class_type,
                "price": round(price, 2),
                "currency": flight.currency,
                "available_seats": fc.available_seats,
                "stops": flight.stops,
                "carbon_kg": flight.carbon_kg_per_passenger,
                "within_budget": price <= budget,
            }
            if price <= budget:
                within_budget.append(item)
            else:
                stretch.append(item)

            if len(within_budget) >= limit and len(stretch) >= 3:
                break

        return {
            "budget": budget,
            "within_budget": within_budget[:limit],
            "stretch_options": stretch[:3],
        }

    async def get_flight(self, flight_id: str) -> Flight:
        result = await self.db.execute(
            select(Flight)
            .options(
                selectinload(Flight.origin),
                selectinload(Flight.destination),
                selectinload(Flight.classes),
            )
            .where(Flight.id == flight_id)
        )
        flight = result.scalar_one_or_none()
        if not flight:
            raise NotFoundError("Flight not found")
        return flight

    async def get_seat_map(self, flight_id: str) -> Tuple[Flight, List[Seat]]:
        flight = await self.get_flight(flight_id)
        result = await self.db.execute(
            select(Seat)
            .options(selectinload(Seat.flight_class))
            .where(Seat.flight_id == flight_id)
            .order_by(Seat.row, Seat.column)
        )
        seats = list(result.scalars().all())
        return flight, seats

    async def get_price_history(
        self, flight_id: str, class_id: Optional[str] = None, limit: int = 90
    ) -> List[PriceHistory]:
        await self.get_flight(flight_id)
        q = select(PriceHistory).where(PriceHistory.flight_id == flight_id)
        if class_id:
            q = q.where(PriceHistory.class_id == class_id)
        q = q.order_by(PriceHistory.recorded_at.desc()).limit(limit)
        result = await self.db.execute(q)
        return list(result.scalars().all())

    async def create_flight(self, data: FlightCreate) -> Flight:
        origin = await self._airport_by_iata(data.origin_iata.upper())
        dest = await self._airport_by_iata(data.destination_iata.upper())
        if origin.id == dest.id:
            raise ValidationError("Origin and destination must differ")
        if data.arrival_time <= data.departure_time:
            raise ValidationError("arrival_time must be after departure_time")

        carbon = PricingService.estimate_carbon_kg(data.distance_km, FareClass.ECONOMY.value)
        flight = Flight(
            flight_number=data.flight_number.upper(),
            airline_code=data.airline_code.upper(),
            origin_id=origin.id,
            destination_id=dest.id,
            departure_time=data.departure_time,
            arrival_time=data.arrival_time,
            aircraft_type=data.aircraft_type,
            base_price=money(data.base_price),
            currency=data.currency,
            distance_km=data.distance_km,
            stops=data.stops,
            gate=data.gate,
            terminal=data.terminal,
            carbon_kg_per_passenger=carbon,
            status=FlightStatus.SCHEDULED.value,
        )
        self.db.add(flight)
        await self.db.flush()

        for fare_class, multiplier in FARE_MULTIPLIERS.items():
            total = DEFAULT_SEATS_PER_CLASS[fare_class]
            price = PricingService.class_price(data.base_price, fare_class.value, multiplier)
            fc = FlightClass(
                flight_id=flight.id,
                class_type=fare_class.value,
                total_seats=total,
                available_seats=total,
                price_multiplier=multiplier,
                current_price=price,
                baggage_kg=BAGGAGE_ALLOWANCE_KG[fare_class],
            )
            self.db.add(fc)
            await self.db.flush()

            self.db.add(
                PriceHistory(
                    flight_id=flight.id,
                    class_id=fc.id,
                    price=price,
                    currency=data.currency,
                )
            )

            if data.generate_seats:
                await self._generate_seats(flight.id, fc)

        await self.db.flush()
        return await self.get_flight(flight.id)

    async def update_flight(self, flight_id: str, data: FlightUpdate) -> Flight:
        flight = await self.get_flight(flight_id)
        updates = data.model_dump(exclude_unset=True)
        for k, v in updates.items():
            setattr(flight, k, v)
        if data.base_price is not None:
            # Update class prices proportionally
            for fc in flight.classes:
                fc.current_price = PricingService.class_price(
                    data.base_price, fc.class_type, fc.price_multiplier
                )
                self.db.add(
                    PriceHistory(
                        flight_id=flight.id,
                        class_id=fc.id,
                        price=fc.current_price,
                        currency=flight.currency,
                    )
                )
        await self.db.flush()
        return await self.get_flight(flight_id)

    async def delete_flight(self, flight_id: str) -> None:
        flight = await self.get_flight(flight_id)
        flight.is_active = False
        flight.status = FlightStatus.CANCELLED.value
        await self.db.flush()

    async def review_stats(self, flight_id: str) -> Tuple[float, int]:
        result = await self.db.execute(
            select(func.avg(Review.rating), func.count(Review.id)).where(
                Review.flight_id == flight_id, Review.is_visible.is_(True)
            )
        )
        avg, count = result.one()
        return (float(avg) if avg else 0.0, int(count or 0))

    async def _airport_by_iata(self, iata: str) -> Airport:
        result = await self.db.execute(select(Airport).where(Airport.iata_code == iata.upper()))
        airport = result.scalar_one_or_none()
        if not airport:
            raise NotFoundError(f"Airport {iata} not found")
        return airport

    async def _generate_seats(self, flight_id: str, fc: FlightClass) -> None:
        """Generate a simple seat map layout per class (non-overlapping rows)."""
        layouts = {
            # class_type: (start_row, columns)
            FareClass.FIRST.value: (1, "AB"),
            FareClass.BUSINESS.value: (5, "ACDF"),
            FareClass.PREMIUM_ECONOMY.value: (12, "ABCD"),
            FareClass.ECONOMY.value: (20, "ABCDEF"),
        }
        start_row, columns = layouts.get(fc.class_type, (30, "ABCDEF"))

        seats_created = 0
        row = start_row
        while seats_created < fc.total_seats:
            for col in columns:
                if seats_created >= fc.total_seats:
                    break
                seat_number = f"{row}{col}"
                is_window = col in (columns[0], columns[-1])
                is_aisle = col in ("C", "D") if len(columns) >= 4 else False
                seat = Seat(
                    flight_id=flight_id,
                    class_id=fc.id,
                    seat_number=seat_number,
                    row=str(row),
                    column=col,
                    status=SeatStatus.AVAILABLE.value,
                    is_window=is_window,
                    is_aisle=is_aisle,
                    is_exit_row=(row in (20, 21)),
                )
                self.db.add(seat)
                seats_created += 1
            row += 1
