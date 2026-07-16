"""Admin analytics schemas."""
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class RevenueAnalytics(BaseModel):
    total_revenue: Decimal
    total_orders: int
    average_order_value: Decimal
    by_route: List[Dict[str, Any]] = []
    by_date: List[Dict[str, Any]] = []
    currency: str = "USD"


class OccupancyAnalytics(BaseModel):
    items: List[Dict[str, Any]]
    overall_occupancy_rate: float


class DashboardStats(BaseModel):
    total_users: int
    total_flights: int
    total_orders: int
    confirmed_orders: int
    total_revenue: Decimal
    active_price_alerts: int
