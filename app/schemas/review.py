"""Review schemas."""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ReviewCreate(BaseModel):
    flight_id: str
    booking_id: Optional[str] = None
    rating: int = Field(..., ge=1, le=5)
    comment: Optional[str] = Field(None, max_length=2000)
    service_rating: Optional[int] = Field(None, ge=1, le=5)
    comfort_rating: Optional[int] = Field(None, ge=1, le=5)
    value_rating: Optional[int] = Field(None, ge=1, le=5)


class ReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    flight_id: str
    rating: int
    comment: Optional[str] = None
    service_rating: Optional[int] = None
    comfort_rating: Optional[int] = None
    value_rating: Optional[int] = None
    created_at: datetime
    user_name: Optional[str] = None


class ReviewListResponse(BaseModel):
    items: List[ReviewResponse]
    average_rating: float
    total: int
