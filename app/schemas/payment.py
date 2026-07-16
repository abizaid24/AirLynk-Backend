"""Payment schemas."""
from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class CreatePaymentIntentRequest(BaseModel):
    order_id: str
    return_url: Optional[str] = None


class PaymentIntentResponse(BaseModel):
    payment_id: str
    order_id: str
    client_secret: Optional[str] = None
    stripe_payment_id: Optional[str] = None
    amount: Decimal
    currency: str
    status: str
    # Demo mode flag when Stripe keys are placeholders
    demo_mode: bool = False
    message: str = "Payment intent created"


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    order_id: str
    amount: Decimal
    currency: str
    stripe_payment_id: Optional[str] = None
    status: str
    payment_method: Optional[str] = None
    receipt_url: Optional[str] = None
    refund_amount: Decimal
    paid_at: Optional[datetime] = None
    created_at: datetime


class DemoConfirmPayment(BaseModel):
    """Confirm payment in demo mode without real Stripe."""

    order_id: str
    payment_id: Optional[str] = None
