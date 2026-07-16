"""Unified order / booking service — core differentiator."""
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import ForbiddenError, NotFoundError, SeatLockError, ValidationError
from app.core.security import generate_order_reference, generate_pnr
from app.models.ancillary import AncillaryService
from app.models.flight import Flight, FlightClass
from app.models.loyalty import LoyaltyTransaction
from app.models.notification import Notification
from app.models.order import Booking, BookingPassenger, Order
from app.models.payment import Payment
from app.models.seat import Seat
from app.models.user import User
from app.schemas.order import AncillaryCreate, OrderCreate
from app.services.pricing_service import PricingService, money
from app.services.seat_lock_service import SeatLockService
from app.utils.constants import (
    ANCILLARY_PRICES,
    AncillaryType,
    BookingStatus,
    LoyaltyTransactionType,
    NotificationType,
    OrderStatus,
    PaymentStatus,
    SeatStatus,
)


class OrderService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.seat_locks = SeatLockService(db)

    async def create_order(
        self,
        data: OrderCreate,
        user: Optional[User] = None,
    ) -> Order:
        if user is None and not data.guest_email:
            raise ValidationError("guest_email required for guest checkout")

        fare_subtotal = Decimal("0")
        ancillary_total = Decimal("0")
        carbon_total = 0.0
        passenger_total = 0
        seat_ids_to_lock: List[str] = []

        order = Order(
            user_id=user.id if user else None,
            guest_email=data.guest_email or (user.email if user else None),
            guest_name=data.guest_name or (user.full_name if user else None),
            order_reference=generate_order_reference(),
            status=OrderStatus.PENDING_PAYMENT.value,
            currency=data.currency,
            notes=data.notes,
            loyalty_points_redeemed=0,
        )
        self.db.add(order)
        await self.db.flush()

        for leg in data.legs:
            flight = await self._get_flight(leg.flight_id)
            fc = await self._get_flight_class(leg.class_id, leg.flight_id)

            if fc.available_seats < len(leg.passengers):
                raise ValidationError(
                    f"Not enough seats in {fc.class_type} on flight {flight.flight_number}"
                )

            unit_fare = money(fc.current_price)
            leg_fare = money(unit_fare * len(leg.passengers))
            leg_tax = money(leg_fare * PricingService.TAX_RATE)
            fare_subtotal += leg_fare
            passenger_total += len(leg.passengers)
            carbon_total += PricingService.estimate_carbon_kg(
                flight.distance_km, fc.class_type
            ) * len(leg.passengers)

            booking = Booking(
                order_id=order.id,
                flight_id=flight.id,
                class_id=fc.id,
                pnr_code=generate_pnr(),
                status=BookingStatus.PENDING.value,
                fare_amount=leg_fare,
                tax_amount=leg_tax,
                passenger_count=len(leg.passengers),
            )
            self.db.add(booking)
            await self.db.flush()

            for pax in leg.passengers:
                seat_id = pax.seat_id
                if seat_id:
                    # Validate and lock seat
                    seat = await self._get_seat(seat_id, flight.id)
                    if seat.class_id != fc.id:
                        raise ValidationError(
                            f"Seat {seat.seat_number} is not in selected fare class"
                        )
                    try:
                        await self.seat_locks.lock_seat(
                            seat_id, user_id=user.id if user else None
                        )
                    except SeatLockError as e:
                        raise SeatLockError(str(e.message if hasattr(e, "message") else e))
                    seat_ids_to_lock.append(seat_id)

                passenger = BookingPassenger(
                    booking_id=booking.id,
                    full_name=pax.full_name,
                    passport_no=pax.passport_no,
                    dob=pax.dob,
                    nationality=pax.nationality,
                    passenger_type=pax.passenger_type,
                    seat_id=seat_id,
                    email=pax.email,
                    phone=pax.phone,
                )
                self.db.add(passenger)

            # Decrement available seats
            fc.available_seats = max(0, fc.available_seats - len(leg.passengers))

        # Ancillaries
        for anc in data.ancillaries:
            price = await self._ancillary_price(anc)
            item = AncillaryService(
                order_id=order.id,
                booking_id=anc.booking_id,
                type=anc.type,
                description=anc.description or anc.type.replace("_", " ").title(),
                quantity=anc.quantity,
                unit_price=money(price),
                price=money(price * anc.quantity),
                currency=data.currency,
            )
            self.db.add(item)
            ancillary_total += money(price * anc.quantity)

        # Loyalty redemption
        points_to_redeem = data.loyalty_points_to_redeem or 0
        if points_to_redeem and user:
            if user.loyalty_points < points_to_redeem:
                raise ValidationError("Insufficient loyalty points")
            order.loyalty_points_redeemed = points_to_redeem
        elif points_to_redeem and not user:
            raise ValidationError("Login required to redeem loyalty points")

        totals = PricingService.compute_order_totals(
            fare_subtotal=fare_subtotal,
            ancillary_total=ancillary_total,
            loyalty_points_redeemed=order.loyalty_points_redeemed,
            passenger_count=passenger_total,
        )
        order.subtotal = totals["subtotal"]
        order.taxes = totals["taxes"]
        order.fees = totals["fees"]
        order.discount = totals["discount"]
        order.total_amount = totals["total_amount"]
        order.carbon_kg_total = round(carbon_total, 2)

        # Provisional loyalty earn (applied on payment confirm)
        primary_class = data.legs[0].class_id
        fc0 = await self._get_flight_class(primary_class, data.legs[0].flight_id)
        order.loyalty_points_earned = PricingService.loyalty_points_earned(
            order.total_amount, fc0.class_type
        )

        await self.db.flush()
        return await self.get_order(order.id)

    async def get_order(self, order_id: str, user: Optional[User] = None) -> Order:
        result = await self.db.execute(
            select(Order)
            .options(
                selectinload(Order.bookings)
                .selectinload(Booking.passengers)
                .selectinload(BookingPassenger.seat),
                selectinload(Order.bookings).selectinload(Booking.flight).selectinload(Flight.origin),
                selectinload(Order.bookings).selectinload(Booking.flight).selectinload(Flight.destination),
                selectinload(Order.bookings).selectinload(Booking.flight_class),
                selectinload(Order.ancillary_services),
                selectinload(Order.payments),
            )
            .where(Order.id == order_id)
        )
        order = result.scalar_one_or_none()
        if not order:
            raise NotFoundError("Order not found")
        if user and order.user_id and order.user_id != user.id and user.role != "admin":
            raise ForbiddenError("Not your order")
        return order

    async def list_orders(
        self,
        user: User,
        page: int = 1,
        page_size: int = 20,
        status: Optional[str] = None,
    ) -> Tuple[List[Order], int]:
        filters = [Order.user_id == user.id]
        if status:
            filters.append(Order.status == status)

        count = (
            await self.db.execute(select(func.count()).select_from(Order).where(*filters))
        ).scalar() or 0

        result = await self.db.execute(
            select(Order)
            .options(
                selectinload(Order.bookings)
                .selectinload(Booking.passengers)
                .selectinload(BookingPassenger.seat),
                selectinload(Order.bookings).selectinload(Booking.flight).selectinload(Flight.origin),
                selectinload(Order.bookings).selectinload(Booking.flight).selectinload(Flight.destination),
                selectinload(Order.bookings).selectinload(Booking.flight_class),
                selectinload(Order.ancillary_services),
                selectinload(Order.payments),
            )
            .where(*filters)
            .order_by(Order.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(result.scalars().unique().all()), count

    async def cancel_order(
        self, order_id: str, user: Optional[User], reason: Optional[str] = None
    ) -> Order:
        order = await self.get_order(order_id, user)
        if order.status in (
            OrderStatus.CANCELLED.value,
            OrderStatus.REFUNDED.value,
        ):
            raise ValidationError("Order already cancelled")
        if order.status == OrderStatus.COMPLETED.value:
            raise ValidationError("Completed orders cannot be cancelled")

        # Release seats
        seat_ids = []
        for booking in order.bookings:
            booking.status = BookingStatus.CANCELLED.value
            for pax in booking.passengers:
                if pax.seat_id:
                    seat_ids.append(pax.seat_id)
            # Restore available seats
            fc = await self._get_flight_class(booking.class_id, booking.flight_id)
            fc.available_seats = min(fc.total_seats, fc.available_seats + booking.passenger_count)

        await self.seat_locks.release_booked(seat_ids)

        was_paid = order.status == OrderStatus.CONFIRMED.value
        order.status = OrderStatus.CANCELLED.value if not was_paid else OrderStatus.REFUNDED.value
        order.cancelled_at = datetime.now(timezone.utc)
        order.cancellation_reason = reason

        # Mark payments refunded
        if was_paid:
            for pay in order.payments:
                if pay.status == PaymentStatus.SUCCEEDED.value:
                    pay.status = PaymentStatus.REFUNDED.value
                    pay.refund_amount = pay.amount

        # Reverse loyalty if needed
        if user and order.loyalty_points_redeemed:
            user.loyalty_points += order.loyalty_points_redeemed
            self.db.add(
                LoyaltyTransaction(
                    user_id=user.id,
                    points=order.loyalty_points_redeemed,
                    type=LoyaltyTransactionType.ADJUST.value,
                    order_id=order.id,
                    description="Refund of redeemed points on cancellation",
                    balance_after=user.loyalty_points,
                )
            )

        if user:
            self.db.add(
                Notification(
                    user_id=user.id,
                    type=NotificationType.BOOKING_CONFIRMATION.value,
                    title="Order cancelled",
                    message=f"Order {order.order_reference} has been cancelled.",
                    link=f"/orders/{order.id}",
                )
            )

        await self.db.flush()
        return await self.get_order(order.id, user)

    async def add_ancillary(
        self, order_id: str, data: AncillaryCreate, user: Optional[User]
    ) -> Order:
        order = await self.get_order(order_id, user)
        if order.status not in (
            OrderStatus.DRAFT.value,
            OrderStatus.PENDING_PAYMENT.value,
            OrderStatus.CONFIRMED.value,
        ):
            raise ValidationError("Cannot add services to this order")

        unit = await self._ancillary_price(data)
        item = AncillaryService(
            order_id=order.id,
            booking_id=data.booking_id,
            type=data.type,
            description=data.description or data.type.replace("_", " ").title(),
            quantity=data.quantity,
            unit_price=money(unit),
            price=money(unit * data.quantity),
            currency=order.currency,
        )
        self.db.add(item)
        order.subtotal = money(order.subtotal + item.price)
        order.taxes = money(order.subtotal * PricingService.TAX_RATE)
        order.total_amount = money(
            order.subtotal + order.taxes + order.fees - order.discount
        )
        await self.db.flush()
        return await self.get_order(order.id, user)

    async def confirm_after_payment(self, order: Order, user: Optional[User] = None) -> Order:
        """Called by payment webhook / demo confirm."""
        order.status = OrderStatus.CONFIRMED.value
        seat_ids = []
        for booking in order.bookings:
            booking.status = BookingStatus.CONFIRMED.value
            for pax in booking.passengers:
                if pax.seat_id:
                    seat_ids.append(pax.seat_id)

        await self.seat_locks.confirm_booking(
            seat_ids, user_id=order.user_id
        )

        if order.user_id:
            result = await self.db.execute(select(User).where(User.id == order.user_id))
            db_user = result.scalar_one_or_none()
            if db_user:
                # Redeem points
                if order.loyalty_points_redeemed:
                    db_user.loyalty_points = max(
                        0, db_user.loyalty_points - order.loyalty_points_redeemed
                    )
                    self.db.add(
                        LoyaltyTransaction(
                            user_id=db_user.id,
                            points=-order.loyalty_points_redeemed,
                            type=LoyaltyTransactionType.REDEEM.value,
                            order_id=order.id,
                            description=f"Redeemed on order {order.order_reference}",
                            balance_after=db_user.loyalty_points,
                        )
                    )
                # Earn points
                if order.loyalty_points_earned:
                    db_user.loyalty_points += order.loyalty_points_earned
                    db_user.loyalty_tier = PricingService.tier_for_points(db_user.loyalty_points)
                    self.db.add(
                        LoyaltyTransaction(
                            user_id=db_user.id,
                            points=order.loyalty_points_earned,
                            type=LoyaltyTransactionType.EARN.value,
                            order_id=order.id,
                            description=f"Earned on order {order.order_reference}",
                            balance_after=db_user.loyalty_points,
                        )
                    )
                self.db.add(
                    Notification(
                        user_id=db_user.id,
                        type=NotificationType.PAYMENT_SUCCESS.value,
                        title="Payment successful",
                        message=f"Order {order.order_reference} is confirmed. Safe travels!",
                        link=f"/orders/{order.id}",
                    )
                )

        await self.db.flush()
        return await self.get_order(order.id)

    def serialize_order(self, order: Order) -> dict:
        """Dict suitable for PDF / email."""
        bookings = []
        for b in order.bookings:
            flight = b.flight
            bookings.append(
                {
                    "id": b.id,
                    "pnr_code": b.pnr_code,
                    "status": b.status,
                    "fare_amount": str(b.fare_amount),
                    "tax_amount": str(b.tax_amount),
                    "passenger_count": b.passenger_count,
                    "flight_id": b.flight_id,
                    "class_id": b.class_id,
                    "flight_number": flight.flight_number if flight else None,
                    "class_type": b.flight_class.class_type if b.flight_class else None,
                    "departure_time": flight.departure_time.isoformat() if flight else None,
                    "arrival_time": flight.arrival_time.isoformat() if flight else None,
                    "origin_code": flight.origin.iata_code if flight and flight.origin else None,
                    "destination_code": (
                        flight.destination.iata_code if flight and flight.destination else None
                    ),
                    "passengers": [
                        {
                            "id": p.id,
                            "full_name": p.full_name,
                            "passport_no": p.passport_no,
                            "passenger_type": p.passenger_type,
                            "seat": (
                                {"id": p.seat.id, "seat_number": p.seat.seat_number, "status": p.seat.status}
                                if p.seat
                                else None
                            ),
                        }
                        for p in b.passengers
                    ],
                }
            )
        return {
            "id": order.id,
            "order_reference": order.order_reference,
            "status": order.status,
            "subtotal": str(order.subtotal),
            "taxes": str(order.taxes),
            "fees": str(order.fees),
            "discount": str(order.discount),
            "total_amount": str(order.total_amount),
            "currency": order.currency,
            "loyalty_points_earned": order.loyalty_points_earned,
            "loyalty_points_redeemed": order.loyalty_points_redeemed,
            "carbon_kg_total": order.carbon_kg_total,
            "notes": order.notes,
            "guest_email": order.guest_email,
            "guest_name": order.guest_name,
            "bookings": bookings,
            "ancillary_services": [
                {
                    "id": a.id,
                    "type": a.type,
                    "description": a.description,
                    "quantity": a.quantity,
                    "unit_price": a.unit_price,
                    "price": a.price,
                    "currency": a.currency,
                }
                for a in order.ancillary_services
            ],
            "payments": [
                {
                    "id": p.id,
                    "amount": p.amount,
                    "currency": p.currency,
                    "status": p.status,
                    "stripe_payment_id": p.stripe_payment_id,
                    "paid_at": p.paid_at,
                }
                for p in order.payments
            ],
            "created_at": order.created_at,
            "updated_at": order.updated_at,
            "cancelled_at": order.cancelled_at,
        }

    async def _get_flight(self, flight_id: str) -> Flight:
        result = await self.db.execute(
            select(Flight)
            .options(selectinload(Flight.origin), selectinload(Flight.destination))
            .where(Flight.id == flight_id, Flight.is_active.is_(True))
        )
        flight = result.scalar_one_or_none()
        if not flight:
            raise NotFoundError("Flight not found")
        return flight

    async def _get_flight_class(self, class_id: str, flight_id: str) -> FlightClass:
        result = await self.db.execute(
            select(FlightClass).where(
                FlightClass.id == class_id, FlightClass.flight_id == flight_id
            )
        )
        fc = result.scalar_one_or_none()
        if not fc:
            raise NotFoundError("Flight class not found")
        return fc

    async def _get_seat(self, seat_id: str, flight_id: str) -> Seat:
        result = await self.db.execute(
            select(Seat).where(Seat.id == seat_id, Seat.flight_id == flight_id)
        )
        seat = result.scalar_one_or_none()
        if not seat:
            raise NotFoundError("Seat not found on this flight")
        return seat

    async def _ancillary_price(self, data: AncillaryCreate) -> Decimal:
        try:
            atype = AncillaryType(data.type)
            return Decimal(str(ANCILLARY_PRICES[atype]))
        except (ValueError, KeyError):
            raise ValidationError(f"Unknown ancillary type: {data.type}")
