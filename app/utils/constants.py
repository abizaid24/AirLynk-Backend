"""Domain constants and enums used across the application."""
from enum import Enum


class UserRole(str, Enum):
    USER = "user"
    ADMIN = "admin"
    GUEST = "guest"


class LoyaltyTier(str, Enum):
    BRONZE = "bronze"
    SILVER = "silver"
    GOLD = "gold"
    PLATINUM = "platinum"


class FlightStatus(str, Enum):
    SCHEDULED = "scheduled"
    BOARDING = "boarding"
    DEPARTED = "departed"
    ARRIVED = "arrived"
    DELAYED = "delayed"
    CANCELLED = "cancelled"


class FareClass(str, Enum):
    ECONOMY = "economy"
    PREMIUM_ECONOMY = "premium_economy"
    BUSINESS = "business"
    FIRST = "first"


class SeatStatus(str, Enum):
    AVAILABLE = "available"
    LOCKED = "locked"
    BOOKED = "booked"
    BLOCKED = "blocked"


class OrderStatus(str, Enum):
    DRAFT = "draft"
    PENDING_PAYMENT = "pending_payment"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"
    COMPLETED = "completed"


class BookingStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    CHECKED_IN = "checked_in"
    COMPLETED = "completed"


class PaymentStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REFUNDED = "refunded"
    PARTIALLY_REFUNDED = "partially_refunded"


class AncillaryType(str, Enum):
    BAGGAGE = "baggage"
    MEAL = "meal"
    LOUNGE = "lounge"
    PRIORITY_BOARDING = "priority_boarding"
    EXTRA_LEGROOM = "extra_legroom"
    TRAVEL_INSURANCE = "travel_insurance"
    WIFI = "wifi"


class OTPPurpose(str, Enum):
    EMAIL_VERIFICATION = "email_verification"
    PASSWORD_RESET = "password_reset"
    LOGIN = "login"


class LoyaltyTransactionType(str, Enum):
    EARN = "earn"
    REDEEM = "redeem"
    ADJUST = "adjust"
    EXPIRE = "expire"


class NotificationType(str, Enum):
    BOOKING_CONFIRMATION = "booking_confirmation"
    PAYMENT_SUCCESS = "payment_success"
    PAYMENT_FAILED = "payment_failed"
    FLIGHT_STATUS = "flight_status"
    PRICE_ALERT = "price_alert"
    LOYALTY = "loyalty"
    SYSTEM = "system"
    OTP = "otp"
    PASSWORD_RESET = "password_reset"


# Default fare class multipliers relative to base_price
FARE_MULTIPLIERS = {
    FareClass.ECONOMY: 1.0,
    FareClass.PREMIUM_ECONOMY: 1.6,
    FareClass.BUSINESS: 3.2,
    FareClass.FIRST: 5.5,
}

# Default seats per class (used when seeding aircraft layouts)
DEFAULT_SEATS_PER_CLASS = {
    FareClass.ECONOMY: 150,
    FareClass.PREMIUM_ECONOMY: 24,
    FareClass.BUSINESS: 20,
    FareClass.FIRST: 8,
}

# Loyalty tier thresholds (points)
LOYALTY_THRESHOLDS = {
    LoyaltyTier.BRONZE: 0,
    LoyaltyTier.SILVER: 5000,
    LoyaltyTier.GOLD: 15000,
    LoyaltyTier.PLATINUM: 40000,
}

# Points earned per USD spent
LOYALTY_POINTS_PER_USD = 10

# Ancillary service base prices (USD)
ANCILLARY_PRICES = {
    AncillaryType.BAGGAGE: 45.0,
    AncillaryType.MEAL: 18.0,
    AncillaryType.LOUNGE: 55.0,
    AncillaryType.PRIORITY_BOARDING: 25.0,
    AncillaryType.EXTRA_LEGROOM: 35.0,
    AncillaryType.TRAVEL_INSURANCE: 29.0,
    AncillaryType.WIFI: 12.0,
}

# Baggage allowances by class (kg)
BAGGAGE_ALLOWANCE_KG = {
    FareClass.ECONOMY: 23,
    FareClass.PREMIUM_ECONOMY: 2 * 23,
    FareClass.BUSINESS: 2 * 32,
    FareClass.FIRST: 3 * 32,
}

# Fare rules summary
FARE_RULES = {
    FareClass.ECONOMY: {
        "changeable": True,
        "change_fee_usd": 75,
        "refundable": False,
        "seat_selection": "paid",
        "cabin_baggage_kg": 7,
        "checked_baggage_kg": 23,
        "miles_multiplier": 1.0,
    },
    FareClass.PREMIUM_ECONOMY: {
        "changeable": True,
        "change_fee_usd": 50,
        "refundable": True,
        "refund_fee_usd": 100,
        "seat_selection": "free",
        "cabin_baggage_kg": 10,
        "checked_baggage_kg": 46,
        "miles_multiplier": 1.5,
    },
    FareClass.BUSINESS: {
        "changeable": True,
        "change_fee_usd": 0,
        "refundable": True,
        "refund_fee_usd": 0,
        "seat_selection": "free",
        "cabin_baggage_kg": 14,
        "checked_baggage_kg": 64,
        "miles_multiplier": 2.5,
        "lounge_access": True,
        "priority_boarding": True,
    },
    FareClass.FIRST: {
        "changeable": True,
        "change_fee_usd": 0,
        "refundable": True,
        "refund_fee_usd": 0,
        "seat_selection": "free",
        "cabin_baggage_kg": 18,
        "checked_baggage_kg": 96,
        "miles_multiplier": 4.0,
        "lounge_access": True,
        "priority_boarding": True,
        "chauffeur": True,
    },
}
