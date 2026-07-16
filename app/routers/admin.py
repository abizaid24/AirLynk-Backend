"""Admin panel — flights CRUD, users, orders, analytics."""
from datetime import datetime
from decimal import Decimal
from math import ceil
from typing import Optional

from fastapi import APIRouter, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.core.dependencies import CurrentAdmin, DbSession
from app.core.exceptions import NotFoundError
from app.models.flight import Flight
from app.models.order import Booking, BookingPassenger, Order
from app.models.payment import Payment
from app.models.price_alert import PriceAlert
from app.models.user import User
from app.schemas.admin import DashboardStats, OccupancyAnalytics, RevenueAnalytics
from app.schemas.flight import (
    AirportResponse,
    FlightClassResponse,
    FlightCreate,
    FlightDetail,
    FlightListItem,
    FlightUpdate,
)
from app.schemas.order import OrderListResponse, OrderResponse
from app.schemas.user import AdminUserStatusUpdate, MessageResponse, UserResponse
from app.services.flight_service import FlightService
from app.services.order_service import OrderService
from app.services.pricing_service import money
from app.utils.constants import OrderStatus, PaymentStatus

router = APIRouter(prefix="/admin", tags=["Admin"])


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


@router.post("/flights", response_model=FlightListItem, status_code=status.HTTP_201_CREATED)
async def admin_create_flight(data: FlightCreate, db: DbSession, admin: CurrentAdmin):
    service = FlightService(db)
    flight = await service.create_flight(data)
    return _flight_item(flight)


@router.put("/flights/{flight_id}", response_model=FlightListItem)
async def admin_update_flight(
    flight_id: str, data: FlightUpdate, db: DbSession, admin: CurrentAdmin
):
    service = FlightService(db)
    flight = await service.update_flight(flight_id, data)
    return _flight_item(flight)


@router.delete("/flights/{flight_id}", response_model=MessageResponse)
async def admin_delete_flight(flight_id: str, db: DbSession, admin: CurrentAdmin):
    service = FlightService(db)
    await service.delete_flight(flight_id)
    return MessageResponse(message="Flight deactivated")


@router.get("/users", response_model=dict)
async def admin_list_users(
    db: DbSession,
    admin: CurrentAdmin,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: Optional[str] = None,
):
    filters = [User.deleted_at.is_(None)]
    if q:
        filters.append(
            (User.email.ilike(f"%{q}%")) | (User.full_name.ilike(f"%{q}%"))
        )
    total = (
        await db.execute(select(func.count()).select_from(User).where(*filters))
    ).scalar() or 0
    result = await db.execute(
        select(User)
        .where(*filters)
        .order_by(User.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    users = list(result.scalars().all())
    return {
        "items": [UserResponse.model_validate(u) for u in users],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": ceil(total / page_size) if page_size else 1,
    }


@router.patch("/users/{user_id}/status", response_model=UserResponse)
async def admin_user_status(
    user_id: str,
    data: AdminUserStatusUpdate,
    db: DbSession,
    admin: CurrentAdmin,
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise NotFoundError("User not found")
    user.is_active = data.is_active
    await db.flush()
    await db.refresh(user)
    return UserResponse.model_validate(user)


@router.get("/orders", response_model=dict)
async def admin_list_orders(
    db: DbSession,
    admin: CurrentAdmin,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: Optional[str] = Query(None, alias="status"),
):
    filters = []
    if status_filter:
        filters.append(Order.status == status_filter)
    total = (
        await db.execute(
            select(func.count()).select_from(Order).where(*filters) if filters
            else select(func.count()).select_from(Order)
        )
    ).scalar() or 0

    q = (
        select(Order)
        .options(
            selectinload(Order.bookings)
            .selectinload(Booking.passengers)
            .selectinload(BookingPassenger.seat),
            selectinload(Order.bookings).selectinload(Booking.flight).selectinload(Flight.origin),
            selectinload(Order.bookings).selectinload(Booking.flight).selectinload(Flight.destination),
            selectinload(Order.bookings).selectinload(Booking.flight_class),
            selectinload(Order.payments),
            selectinload(Order.ancillary_services),
        )
        .order_by(Order.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    if filters:
        q = q.where(*filters)
    result = await db.execute(q)
    orders = list(result.scalars().unique().all())
    service = OrderService(db)
    return {
        "items": [service.serialize_order(o) for o in orders],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/analytics/revenue", response_model=RevenueAnalytics)
async def revenue_analytics(
    db: DbSession,
    admin: CurrentAdmin,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
):
    filters = [Payment.status == PaymentStatus.SUCCEEDED.value]
    if date_from:
        filters.append(Payment.paid_at >= datetime.fromisoformat(date_from))
    if date_to:
        filters.append(Payment.paid_at <= datetime.fromisoformat(date_to))

    total_revenue = (
        await db.execute(select(func.coalesce(func.sum(Payment.amount), 0)).where(*filters))
    ).scalar() or 0
    total_orders = (
        await db.execute(
            select(func.count()).select_from(Order).where(
                Order.status.in_(
                    [OrderStatus.CONFIRMED.value, OrderStatus.COMPLETED.value]
                )
            )
        )
    ).scalar() or 0
    rev = money(total_revenue)
    aov = money(rev / total_orders) if total_orders else money(0)

    # By date
    by_date_rows = (
        await db.execute(
            select(
                func.date(Payment.paid_at).label("day"),
                func.sum(Payment.amount).label("revenue"),
                func.count(Payment.id).label("count"),
            )
            .where(*filters)
            .group_by(func.date(Payment.paid_at))
            .order_by(func.date(Payment.paid_at))
        )
    ).all()
    by_date = [
        {"date": str(r.day), "revenue": float(r.revenue or 0), "count": r.count}
        for r in by_date_rows
        if r.day
    ]

    return RevenueAnalytics(
        total_revenue=rev,
        total_orders=total_orders,
        average_order_value=aov,
        by_route=[],  # can be extended with join on bookings/flights
        by_date=by_date,
    )


@router.get("/analytics/occupancy", response_model=OccupancyAnalytics)
async def occupancy_analytics(db: DbSession, admin: CurrentAdmin):
    result = await db.execute(
        select(Flight)
        .options(selectinload(Flight.classes), selectinload(Flight.origin), selectinload(Flight.destination))
        .where(Flight.is_active.is_(True))
        .limit(100)
    )
    flights = list(result.scalars().unique().all())
    items = []
    rates = []
    for f in flights:
        total = sum(c.total_seats for c in f.classes) or 1
        available = sum(c.available_seats for c in f.classes)
        booked = total - available
        rate = round((booked / total) * 100, 2)
        rates.append(rate)
        items.append(
            {
                "flight_id": f.id,
                "flight_number": f.flight_number,
                "route": f"{f.origin.iata_code}-{f.destination.iata_code}",
                "departure_time": f.departure_time.isoformat(),
                "total_seats": total,
                "booked_seats": booked,
                "occupancy_rate": rate,
            }
        )
    overall = round(sum(rates) / len(rates), 2) if rates else 0.0
    return OccupancyAnalytics(items=items, overall_occupancy_rate=overall)


@router.get("/analytics/dashboard", response_model=DashboardStats)
async def dashboard(db: DbSession, admin: CurrentAdmin):
    total_users = (
        await db.execute(
            select(func.count()).select_from(User).where(User.deleted_at.is_(None))
        )
    ).scalar() or 0
    total_flights = (
        await db.execute(
            select(func.count()).select_from(Flight).where(Flight.is_active.is_(True))
        )
    ).scalar() or 0
    total_orders = (await db.execute(select(func.count()).select_from(Order))).scalar() or 0
    confirmed = (
        await db.execute(
            select(func.count()).select_from(Order).where(
                Order.status == OrderStatus.CONFIRMED.value
            )
        )
    ).scalar() or 0
    revenue = (
        await db.execute(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.status == PaymentStatus.SUCCEEDED.value
            )
        )
    ).scalar() or 0
    alerts = (
        await db.execute(
            select(func.count()).select_from(PriceAlert).where(PriceAlert.is_active.is_(True))
        )
    ).scalar() or 0
    return DashboardStats(
        total_users=total_users,
        total_flights=total_flights,
        total_orders=total_orders,
        confirmed_orders=confirmed,
        total_revenue=money(revenue),
        active_price_alerts=alerts,
    )
