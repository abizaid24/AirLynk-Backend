"""Flight search, detail, seats, price history."""
from math import ceil
from typing import Optional

from fastapi import APIRouter, Query

from app.core.dependencies import DbSession
from app.schemas.flight import (
    AirportResponse,
    FlightClassResponse,
    FlightDetail,
    FlightListItem,
    PaginatedFlights,
    PriceHistoryPoint,
    SeatMapResponse,
    SeatMapSeat,
)
from app.services.flight_service import FlightService
from app.utils.constants import SeatStatus

router = APIRouter(prefix="/flights", tags=["Flights & Search"])


def _flight_item(flight) -> FlightListItem:
    classes = [FlightClassResponse.model_validate(c) for c in flight.classes]
    lowest = min((c.current_price for c in flight.classes), default=flight.base_price)
    return FlightListItem(
        id=flight.id,
        flight_number=flight.flight_number,
        airline_code=flight.airline_code,
        origin=AirportResponse.model_validate(flight.origin),
        destination=AirportResponse.model_validate(flight.destination),
        departure_time=flight.departure_time,
        arrival_time=flight.arrival_time,
        duration_minutes=flight.duration_minutes,
        aircraft_type=flight.aircraft_type,
        base_price=flight.base_price,
        currency=flight.currency,
        status=flight.status,
        stops=flight.stops,
        distance_km=flight.distance_km,
        carbon_kg_per_passenger=flight.carbon_kg_per_passenger,
        classes=classes,
        lowest_price=lowest,
    )


@router.get("", response_model=PaginatedFlights)
async def search_flights(
    db: DbSession,
    origin: str = Query(..., min_length=3, max_length=3),
    destination: str = Query(..., min_length=3, max_length=3),
    date: Optional[str] = Query(None, description="YYYY-MM-DD"),
    flexible_days: int = Query(0, ge=0, le=7),
    class_type: Optional[str] = None,
    passengers: int = Query(1, ge=1, le=9),
    max_stops: Optional[int] = Query(None, ge=0),
    max_price: Optional[float] = None,
    sort_by: str = Query("price"),
    sort_order: str = Query("asc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    service = FlightService(db)
    flights, total = await service.search(
        origin=origin,
        destination=destination,
        date=date,
        flexible_days=flexible_days,
        class_type=class_type,
        passengers=passengers,
        max_stops=max_stops,
        max_price=max_price,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    items = [_flight_item(f) for f in flights]
    pages = ceil(total / page_size) if page_size else 1
    return PaginatedFlights(
        items=items, total=total, page=page, page_size=page_size, pages=pages
    )


@router.get("/{flight_id}", response_model=FlightDetail)
async def flight_detail(flight_id: str, db: DbSession):
    service = FlightService(db)
    flight = await service.get_flight(flight_id)
    avg, count = await service.review_stats(flight_id)
    base = _flight_item(flight)
    return FlightDetail(
        **base.model_dump(),
        gate=flight.gate,
        terminal=flight.terminal,
        average_rating=avg,
        review_count=count,
    )


@router.get("/{flight_id}/seats", response_model=SeatMapResponse)
async def seat_map(flight_id: str, db: DbSession):
    service = FlightService(db)
    flight, seats = await service.get_seat_map(flight_id)
    seat_items = []
    by_class: dict = {}
    for s in seats:
        class_type = s.flight_class.class_type if s.flight_class else None
        item = SeatMapSeat(
            id=s.id,
            seat_number=s.seat_number,
            row=s.row,
            column=s.column,
            status=s.status,
            is_window=s.is_window,
            is_aisle=s.is_aisle,
            is_exit_row=s.is_exit_row,
            class_type=class_type,
            is_available=s.is_available(),
        )
        seat_items.append(item)
        key = class_type or "unknown"
        by_class.setdefault(key, []).append(item.model_dump())
    return SeatMapResponse(flight_id=flight.id, seats=seat_items, by_class=by_class)


@router.get("/{flight_id}/price-history", response_model=list[PriceHistoryPoint])
async def price_history(
    flight_id: str,
    db: DbSession,
    class_id: Optional[str] = None,
    limit: int = Query(90, ge=1, le=365),
):
    service = FlightService(db)
    history = await service.get_price_history(flight_id, class_id=class_id, limit=limit)
    return [PriceHistoryPoint.model_validate(h) for h in history]
