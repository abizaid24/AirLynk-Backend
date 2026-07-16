"""Dynamic pricing, taxes, carbon, and loyalty calculations."""
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from app.core.config import settings
from app.utils.constants import (
    FARE_MULTIPLIERS,
    FareClass,
    LOYALTY_POINTS_PER_USD,
    LOYALTY_THRESHOLDS,
    LoyaltyTier,
)


def money(value: float | Decimal | int) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class PricingService:
    TAX_RATE = Decimal("0.12")  # 12% tax (transparent, shown upfront)
    BOOKING_FEE = Decimal("5.00")  # flat transparent fee

    @classmethod
    def class_price(cls, base_price: Decimal | float, class_type: str, multiplier: Optional[float] = None) -> Decimal:
        base = money(base_price)
        if multiplier is not None:
            m = Decimal(str(multiplier))
        else:
            try:
                m = Decimal(str(FARE_MULTIPLIERS[FareClass(class_type)]))
            except (ValueError, KeyError):
                m = Decimal("1.0")
        return money(base * m)

    @classmethod
    def compute_order_totals(
        cls,
        fare_subtotal: Decimal,
        ancillary_total: Decimal = Decimal("0"),
        loyalty_points_redeemed: int = 0,
        passenger_count: int = 1,
    ) -> dict:
        subtotal = money(fare_subtotal + ancillary_total)
        taxes = money(subtotal * cls.TAX_RATE)
        fees = money(cls.BOOKING_FEE * max(passenger_count, 1))
        # 100 points = $1 discount
        discount = money(Decimal(loyalty_points_redeemed) / Decimal("100"))
        if discount > subtotal + taxes + fees:
            discount = money(subtotal + taxes + fees)
        total = money(subtotal + taxes + fees - discount)
        if total < 0:
            total = money(0)
        return {
            "subtotal": subtotal,
            "taxes": taxes,
            "fees": fees,
            "discount": discount,
            "total_amount": total,
        }

    @classmethod
    def loyalty_points_earned(cls, total_amount: Decimal, class_type: str = "economy") -> int:
        multiplier = {
            FareClass.ECONOMY.value: 1.0,
            FareClass.PREMIUM_ECONOMY.value: 1.5,
            FareClass.BUSINESS.value: 2.5,
            FareClass.FIRST.value: 4.0,
        }.get(class_type, 1.0)
        return int(float(total_amount) * LOYALTY_POINTS_PER_USD * multiplier)

    @classmethod
    def tier_for_points(cls, points: int) -> str:
        tier = LoyaltyTier.BRONZE
        for t, threshold in sorted(LOYALTY_THRESHOLDS.items(), key=lambda x: x[1]):
            if points >= threshold:
                tier = t
        return tier.value

    @classmethod
    def next_tier_info(cls, points: int) -> tuple[Optional[str], Optional[int]]:
        ordered = sorted(LOYALTY_THRESHOLDS.items(), key=lambda x: x[1])
        for tier, threshold in ordered:
            if points < threshold:
                return tier.value, threshold - points
        return None, None

    @classmethod
    def estimate_carbon_kg(cls, distance_km: float, class_type: str = "economy") -> float:
        rates = {
            FareClass.ECONOMY.value: settings.CARBON_KG_PER_KM_ECONOMY,
            FareClass.PREMIUM_ECONOMY.value: settings.CARBON_KG_PER_KM_PREMIUM,
            FareClass.BUSINESS.value: settings.CARBON_KG_PER_KM_BUSINESS,
            FareClass.FIRST.value: settings.CARBON_KG_PER_KM_FIRST,
        }
        rate = rates.get(class_type, settings.CARBON_KG_PER_KM_ECONOMY)
        return round(distance_km * rate, 2)

    @classmethod
    def dynamic_price_adjustment(
        cls,
        base: Decimal,
        available_seats: int,
        total_seats: int,
        days_until_departure: int,
    ) -> Decimal:
        """Simple demand-based pricing for demo realism."""
        if total_seats <= 0:
            return money(base)
        occupancy = 1 - (available_seats / total_seats)
        demand_factor = Decimal("1") + Decimal(str(round(occupancy * 0.35, 4)))
        if days_until_departure <= 3:
            demand_factor += Decimal("0.20")
        elif days_until_departure <= 7:
            demand_factor += Decimal("0.10")
        elif days_until_departure >= 60:
            demand_factor -= Decimal("0.08")
        return money(base * demand_factor)
