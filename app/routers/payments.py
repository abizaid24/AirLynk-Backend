"""Payment routes — Stripe + demo confirm."""
from fastapi import APIRouter, BackgroundTasks, Header, Request

from app.core.dependencies import CurrentUser, DbSession, OptionalUser
from app.schemas.payment import (
    CreatePaymentIntentRequest,
    DemoConfirmPayment,
    PaymentIntentResponse,
    PaymentResponse,
)
from app.services.email_service import EmailService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService

router = APIRouter(prefix="/payments", tags=["Payments"])


@router.post("/create-intent", response_model=PaymentIntentResponse)
async def create_payment_intent(
    data: CreatePaymentIntentRequest,
    db: DbSession,
    user: OptionalUser,
):
    service = PaymentService(db)
    payment = await service.create_intent(
        data.order_id, user_id=user.id if user else None
    )
    return PaymentIntentResponse(
        payment_id=payment.id,
        order_id=payment.order_id,
        client_secret=payment.stripe_client_secret,
        stripe_payment_id=payment.stripe_payment_id,
        amount=payment.amount,
        currency=payment.currency,
        status=payment.status,
        demo_mode=service.demo_mode,
        message=(
            "Demo mode: call POST /api/v1/payments/demo-confirm to complete payment"
            if service.demo_mode
            else "Payment intent created"
        ),
    )


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    db: DbSession,
    stripe_signature: str = Header(None, alias="Stripe-Signature"),
):
    payload = await request.body()
    service = PaymentService(db)
    return await service.handle_webhook(payload, stripe_signature or "")


@router.get("/{order_id}", response_model=PaymentResponse)
async def payment_status(order_id: str, db: DbSession, user: OptionalUser):
    service = PaymentService(db)
    payment = await service.get_payment_for_order(order_id)
    return PaymentResponse.model_validate(payment)


@router.post("/demo-confirm", response_model=PaymentResponse)
async def demo_confirm_payment(
    data: DemoConfirmPayment,
    db: DbSession,
    background_tasks: BackgroundTasks,
    user: OptionalUser = None,
):
    """Complete payment without Stripe — for local demos and tests."""
    service = PaymentService(db)
    payment = await service.demo_confirm(data.order_id, data.payment_id)
    # Email confirmation
    order_service = OrderService(db)
    order = await order_service.get_order(data.order_id)
    email = order.guest_email
    if email:
        pnr = order.bookings[0].pnr_code if order.bookings else "N/A"
        background_tasks.add_task(
            EmailService.booking_confirmation,
            email,
            order.order_reference,
            f"{order.currency} {order.total_amount}",
            pnr,
        )
    return PaymentResponse.model_validate(payment)
