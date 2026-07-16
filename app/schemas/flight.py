"""Flight search and detail schemas."""
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class AirportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    iata_code: str
    name: str
    city: str
    country: str
    timezone: str


class FlightClassResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    class_type: str
    total_seats: int
    available_seats: int
    price_multiplier: float
    current_price: Decimal
    baggage_kg: int


class FlightSearchQuery(BaseModel):
    origin: str = Field(..., min_length=3, max_length=3, description="IATA origin code")
    destination: str = Field(..., min_length=3, max_length=3, description="IATA dest code")
    date: Optional[str] = Field(None, description="YYYY-MM-DD")
    flexible_days: int = Field(0, ge=0, le=7, description="± days for flexible search")
    class_type: Optional[str] = None
    passengers: int = Field(1, ge=1, le=9)
    max_stops: Optional[int] = Field(None, ge=0)
    max_price: Optional[float] = None
    sort_by: str = Field("price", description="price | duration | departure")
    sort_order: str = Field("asc", description="asc | desc")
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)


class FlightListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    flight_number: str
    airline_code: str
    origin: AirportResponse
    destination: AirportResponse
    departure_time: datetime
    arrival_time: datetime
    duration_minutes: int
    aircraft_type: str
    base_price: Decimal
    currency: str
    status: str
    stops: int
    distance_km: float
    carbon_kg_per_passenger: Optional[float] = None
    classes: List[FlightClassResponse] = []
    lowest_price: Optional[Decimal] = None


class FlightDetail(FlightListItem):
    gate: Optional[str] = None
    terminal: Optional[str] = None
    average_rating: Optional[float] = None
    review_count: int = 0


class FlightCreate(BaseModel):
    flight_number: str = Field(..., max_length=10)
    airline_code: str = Field("AL", max_length=3)
    origin_iata: str = Field(..., min_length=3, max_length=3)
    destination_iata: str = Field(..., min_length=3, max_length=3)
    departure_time: datetime
    arrival_time: datetime
    aircraft_type: str = "A320"
    base_price: Decimal = Field(..., gt=0)
    currency: str = "USD"
    distance_km: float = 0
    stops: int = 0
    gate: Optional[str] = None
    terminal: Optional[str] = None
    generate_seats: bool = True


class FlightUpdate(BaseModel):
    departure_time: Optional[datetime] = None
    arrival_time: Optional[datetime] = None
    base_price: Optional[Decimal] = None
    status: Optional[str] = None
    gate: Optional[str] = None
    terminal: Optional[str] = None
    is_active: Optional[bool] = None
    aircraft_type: Optional[str] = None


class PriceHistoryPoint(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    price: Decimal
    currency: str
    recorded_at: datetime
    class_id: Optional[str] = None


class SeatMapSeat(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    seat_number: str
    row: str
    column: str
    status: str
    is_window: bool
    is_aisle: bool
    is_exit_row: bool
    class_type: Optional[str] = None
    is_available: bool = True


class SeatMapResponse(BaseModel):
    flight_id: str
    seats: List[SeatMapSeat]
    by_class: dict = {}


class PaginatedFlights(BaseModel):
    items: List[FlightListItem]
    total: int
    page: int
    page_size: int
    pages: int
