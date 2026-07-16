"""Order, booking, passenger, and ancillary schemas."""
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class PassengerCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    passport_no: Optional[str] = Field(None, max_length=50)
    dob: Optional[datetime] = None
    nationality: Optional[str] = None
    passenger_type: str = Field("adult", description="adult | child | infant")
    seat_id: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None


class AncillaryCreate(BaseModel):
    type: str
    quantity: int = Field(1, ge=1, le=10)
    description: Optional[str] = None
    booking_id: Optional[str] = None


class BookingLegCreate(BaseModel):
    flight_id: str
    class_id: str
    passengers: List[PassengerCreate] = Field(..., min_length=1, max_length=9)


class OrderCreate(BaseModel):
    """Create unified order: flight + passengers + seats + add-ons in one call."""

    legs: List[BookingLegCreate] = Field(..., min_length=1, max_length=4)
    ancillaries: List[AncillaryCreate] = []
    guest_email: Optional[EmailStr] = None
    guest_name: Optional[str] = None
    loyalty_points_to_redeem: int = Field(0, ge=0)
    currency: str = "USD"
    notes: Optional[str] = None


class SeatInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    seat_number: str
    status: str


class PassengerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    passport_no: Optional[str] = None
    dob: Optional[datetime] = None
    nationality: Optional[str] = None
    passenger_type: str
    seat: Optional[SeatInfo] = None
    email: Optional[str] = None
    phone: Optional[str] = None


class AncillaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    type: str
    description: Optional[str] = None
    quantity: int
    unit_price: Decimal
    price: Decimal
    currency: str


class BookingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    flight_id: str
    class_id: str
    pnr_code: str
    status: str
    fare_amount: Decimal
    tax_amount: Decimal
    passenger_count: int
    passengers: List[PassengerResponse] = []
    flight_number: Optional[str] = None
    class_type: Optional[str] = None
    departure_time: Optional[datetime] = None
    arrival_time: Optional[datetime] = None
    origin_code: Optional[str] = None
    destination_code: Optional[str] = None


class PaymentBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    amount: Decimal
    currency: str
    status: str
    stripe_payment_id: Optional[str] = None
    paid_at: Optional[datetime] = None


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    order_reference: str
    status: str
    subtotal: Decimal
    taxes: Decimal
    fees: Decimal
    discount: Decimal
    total_amount: Decimal
    currency: str
    loyalty_points_earned: int
    loyalty_points_redeemed: int
    carbon_kg_total: Optional[float] = None
    notes: Optional[str] = None
    guest_email: Optional[str] = None
    guest_name: Optional[str] = None
    bookings: List[BookingResponse] = []
    ancillary_services: List[AncillaryResponse] = []
    payments: List[PaymentBrief] = []
    created_at: datetime
    updated_at: datetime
    cancelled_at: Optional[datetime] = None


class OrderCancelRequest(BaseModel):
    reason: Optional[str] = None


class OrderListResponse(BaseModel):
    items: List[OrderResponse]
    total: int
    page: int
    page_size: int
