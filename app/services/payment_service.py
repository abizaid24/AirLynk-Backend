"""Stripe payment integration with demo-mode fallback."""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import NotFoundError, PaymentError, ValidationError
from app.models.order import Order
from app.models.payment import Payment
from app.services.order_service import OrderService
from app.services.pricing_service import money
from app.utils.constants import OrderStatus, PaymentStatus
from app.utils.logger import logger


class PaymentService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.order_service = OrderService(db)

    @property
    def demo_mode(self) -> bool:
        key = settings.STRIPE_SECRET_KEY or ""
        return (
            not key
            or key.startswith("sk_test_placeholder")
            or key == "sk_test_placeholder"
        )

    async def create_intent(self, order_id: str, user_id: Optional[str] = None) -> Payment:
        order = await self.order_service.get_order(order_id)
        if user_id and order.user_id and order.user_id != user_id:
            raise PaymentError("Order does not belong to user")
        if order.status not in (
            OrderStatus.PENDING_PAYMENT.value,
            OrderStatus.DRAFT.value,
        ):
            raise ValidationError(f"Order status {order.status} is not payable")
        if order.total_amount <= 0:
            raise ValidationError("Order total must be positive")

        amount = money(order.total_amount)
        currency = (order.currency or settings.STRIPE_CURRENCY).lower()

        if self.demo_mode:
            payment = Payment(
                order_id=order.id,
                amount=amount,
                currency=currency.upper(),
                stripe_payment_id=f"pi_demo_{uuid4().hex[:16]}",
                stripe_client_secret=f"pi_demo_secret_{uuid4().hex[:16]}",
                status=PaymentStatus.PENDING.value,
                payment_method="card_demo",
            )
            self.db.add(payment)
            order.status = OrderStatus.PENDING_PAYMENT.value
            await self.db.flush()
            await self.db.refresh(payment)
            logger.info("Demo payment intent created for order %s", order.order_reference)
            return payment

        try:
            import stripe

            stripe.api_key = settings.STRIPE_SECRET_KEY
            intent = stripe.PaymentIntent.create(
                amount=int(amount * 100),  # cents
                currency=currency,
                metadata={
                    "order_id": order.id,
                    "order_reference": order.order_reference,
                },
                automatic_payment_methods={"enabled": True},
            )
            payment = Payment(
                order_id=order.id,
                amount=amount,
                currency=currency.upper(),
                stripe_payment_id=intent.id,
                stripe_client_secret=intent.client_secret,
                status=PaymentStatus.PENDING.value,
            )
            self.db.add(payment)
            order.status = OrderStatus.PENDING_PAYMENT.value
            await self.db.flush()
            await self.db.refresh(payment)
            return payment
        except Exception as e:
            logger.error("Stripe create intent failed: %s", e)
            raise PaymentError(f"Failed to create payment intent: {e}")

    async def handle_webhook(self, payload: bytes, sig_header: str) -> dict:
        if self.demo_mode:
            return {"status": "ignored", "reason": "demo_mode"}

        import stripe

        stripe.api_key = settings.STRIPE_SECRET_KEY
        try:
            event = stripe.Webhook.construct_event(
                payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
            )
        except Exception as e:
            raise PaymentError(f"Webhook signature verification failed: {e}")

        if event["type"] == "payment_intent.succeeded":
            intent = event["data"]["object"]
            await self._mark_succeeded(intent["id"], intent.get("payment_method"))
        elif event["type"] == "payment_intent.payment_failed":
            intent = event["data"]["object"]
            await self._mark_failed(intent["id"], str(intent.get("last_payment_error")))

        return {"status": "ok", "type": event["type"]}

    async def demo_confirm(self, order_id: str, payment_id: Optional[str] = None) -> Payment:
        """Confirm payment without Stripe — for demos and tests."""
        order = await self.order_service.get_order(order_id)
        payment: Optional[Payment] = None
        if payment_id:
            result = await self.db.execute(select(Payment).where(Payment.id == payment_id))
            payment = result.scalar_one_or_none()
        if payment is None:
            result = await self.db.execute(
                select(Payment)
                .where(Payment.order_id == order_id)
                .order_by(Payment.created_at.desc())
            )
            payment = result.scalars().first()
        if payment is None:
            # Auto-create demo payment
            payment = await self.create_intent(order_id)

        payment.status = PaymentStatus.SUCCEEDED.value
        payment.paid_at = datetime.now(timezone.utc)
        payment.payment_method = payment.payment_method or "card_demo"
        await self.db.flush()
        await self.order_service.confirm_after_payment(order)
        await self.db.refresh(payment)
        return payment

    async def get_payment_for_order(self, order_id: str) -> Payment:
        result = await self.db.execute(
            select(Payment)
            .where(Payment.order_id == order_id)
            .order_by(Payment.created_at.desc())
        )
        payment = result.scalars().first()
        if not payment:
            raise NotFoundError("No payment found for this order")
        return payment

    async def _mark_succeeded(self, stripe_payment_id: str, method: Optional[str] = None) -> None:
        result = await self.db.execute(
            select(Payment).where(Payment.stripe_payment_id == stripe_payment_id)
        )
        payment = result.scalar_one_or_none()
        if not payment:
            logger.warning("Payment not found for Stripe id %s", stripe_payment_id)
            return
        payment.status = PaymentStatus.SUCCEEDED.value
        payment.paid_at = datetime.now(timezone.utc)
        if method:
            payment.payment_method = str(method)
        order = await self.order_service.get_order(payment.order_id)
        await self.order_service.confirm_after_payment(order)
        await self.db.flush()

    async def _mark_failed(self, stripe_payment_id: str, reason: Optional[str] = None) -> None:
        result = await self.db.execute(
            select(Payment).where(Payment.stripe_payment_id == stripe_payment_id)
        )
        payment = result.scalar_one_or_none()
        if not payment:
            return
        payment.status = PaymentStatus.FAILED.value
        payment.failure_reason = reason
        await self.db.flush()
