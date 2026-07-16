"""Price alert schemas."""
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class PriceAlertCreate(BaseModel):
    origin_code: str = Field(..., min_length=3, max_length=3)
    destination_code: str = Field(..., min_length=3, max_length=3)
    target_price: Decimal = Field(..., gt=0)
    currency: str = "USD"
    class_type: Optional[str] = None
    travel_date_from: Optional[datetime] = None
    travel_date_to: Optional[datetime] = None


class PriceAlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    origin_code: str
    destination_code: str
    target_price: Decimal
    currency: str
    class_type: Optional[str] = None
    travel_date_from: Optional[datetime] = None
    travel_date_to: Optional[datetime] = None
    is_active: bool
    last_lowest_price: Optional[Decimal] = None
    last_checked_at: Optional[datetime] = None
    created_at: datetime


class PriceAlertList(BaseModel):
    items: List[PriceAlertResponse]
    total: int
