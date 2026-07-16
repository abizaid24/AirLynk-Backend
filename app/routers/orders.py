"""Orders & bookings — unified trip view."""
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Query, Response, status

from app.core.dependencies import CurrentUser, DbSession, OptionalUser
from app.schemas.order import (
    AncillaryCreate,
    OrderCancelRequest,
    OrderCreate,
    OrderListResponse,
    OrderResponse,
)
from app.schemas.user import MessageResponse
from app.services.email_service import EmailService
from app.services.order_service import OrderService
from app.services.pdf_service import PDFService

router = APIRouter(prefix="/orders", tags=["Orders & Bookings"])


def _to_response(order) -> OrderResponse:
    data = OrderService(None).serialize_order(order) if False else None  # type hint quiet
    # Build from ORM with enriched booking fields
    from app.schemas.order import (
        AncillaryResponse,
        BookingResponse,
        PassengerResponse,
        PaymentBrief,
        SeatInfo,
    )

    bookings = []
    for b in order.bookings:
        flight = b.flight
        passengers = []
        for p in b.passengers:
            seat = None
            if p.seat:
                seat = SeatInfo(id=p.seat.id, seat_number=p.seat.seat_number, status=p.seat.status)
            passengers.append(
                PassengerResponse(
                    id=p.id,
                    full_name=p.full_name,
                    passport_no=p.passport_no,
                    dob=p.dob,
                    nationality=p.nationality,
                    passenger_type=p.passenger_type,
                    seat=seat,
                    email=p.email,
                    phone=p.phone,
                )
            )
        bookings.append(
            BookingResponse(
                id=b.id,
                flight_id=b.flight_id,
                class_id=b.class_id,
                pnr_code=b.pnr_code,
                status=b.status,
                fare_amount=b.fare_amount,
                tax_amount=b.tax_amount,
                passenger_count=b.passenger_count,
                passengers=passengers,
                flight_number=flight.flight_number if flight else None,
                class_type=b.flight_class.class_type if b.flight_class else None,
                departure_time=flight.departure_time if flight else None,
                arrival_time=flight.arrival_time if flight else None,
                origin_code=flight.origin.iata_code if flight and flight.origin else None,
                destination_code=(
                    flight.destination.iata_code if flight and flight.destination else None
                ),
            )
        )

    return OrderResponse(
        id=order.id,
        order_reference=order.order_reference,
        status=order.status,
        subtotal=order.subtotal,
        taxes=order.taxes,
        fees=order.fees,
        discount=order.discount,
        total_amount=order.total_amount,
        currency=order.currency,
        loyalty_points_earned=order.loyalty_points_earned,
        loyalty_points_redeemed=order.loyalty_points_redeemed,
        carbon_kg_total=order.carbon_kg_total,
        notes=order.notes,
        guest_email=order.guest_email,
        guest_name=order.guest_name,
        bookings=bookings,
        ancillary_services=[
            AncillaryResponse.model_validate(a) for a in order.ancillary_services
        ],
        payments=[PaymentBrief.model_validate(p) for p in order.payments],
        created_at=order.created_at,
        updated_at=order.updated_at,
        cancelled_at=order.cancelled_at,
    )


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(data: OrderCreate, db: DbSession, user: OptionalUser):
    service = OrderService(db)
    order = await service.create_order(data, user=user)
    return _to_response(order)


@router.get("", response_model=OrderListResponse)
async def list_orders(
    user: CurrentUser,
    db: DbSession,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: Optional[str] = Query(None, alias="status"),
):
    service = OrderService(db)
    orders, total = await service.list_orders(
        user, page=page, page_size=page_size, status=status_filter
    )
    return OrderListResponse(
        items=[_to_response(o) for o in orders],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(order_id: str, db: DbSession, user: OptionalUser):
    service = OrderService(db)
    order = await service.get_order(order_id, user=user)
    return _to_response(order)


@router.patch("/{order_id}/cancel", response_model=OrderResponse)
async def cancel_order(
    order_id: str,
    db: DbSession,
    user: OptionalUser,
    body: OrderCancelRequest = OrderCancelRequest(),
):
    service = OrderService(db)
    order = await service.cancel_order(order_id, user=user, reason=body.reason)
    return _to_response(order)


@router.get("/{order_id}/ticket")
async def download_ticket(order_id: str, db: DbSession, user: OptionalUser):
    service = OrderService(db)
    order = await service.get_order(order_id, user=user)
    pdf_bytes = PDFService.generate_eticket(service.serialize_order(order))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="eticket_{order.order_reference}.pdf"'
        },
    )


@router.post("/{order_id}/ancillary", response_model=OrderResponse)
async def add_ancillary(
    order_id: str,
    data: AncillaryCreate,
    db: DbSession,
    user: OptionalUser,
):
    service = OrderService(db)
    order = await service.add_ancillary(order_id, data, user=user)
    return _to_response(order)
