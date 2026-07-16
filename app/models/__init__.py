"""SQLAlchemy ORM models — import all so Alembic and metadata see them."""
from app.models.user import User, OTPVerification, RefreshToken
from app.models.flight import Airport, Flight, FlightClass, PriceHistory
from app.models.seat import Seat
from app.models.order import Order, Booking, BookingPassenger
from app.models.ancillary import AncillaryService
from app.models.payment import Payment
from app.models.loyalty import LoyaltyTransaction
from app.models.review import Review
from app.models.price_alert import PriceAlert
from app.models.ai_conversation import AIConversation
from app.models.notification import Notification

__all__ = [
    "User",
    "OTPVerification",
    "RefreshToken",
    "Airport",
    "Flight",
    "FlightClass",
    "PriceHistory",
    "Seat",
    "Order",
    "Booking",
    "BookingPassenger",
    "AncillaryService",
    "Payment",
    "LoyaltyTransaction",
    "Review",
    "PriceAlert",
    "AIConversation",
    "Notification",
]
