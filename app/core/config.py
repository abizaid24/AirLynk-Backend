"""Application configuration via Pydantic Settings."""
from functools import lru_cache
from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    APP_NAME: str = "AirLynk"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    SECRET_KEY: str = "change-me-in-production-use-openssl-rand-hex-32"
    ALLOWED_ORIGINS: str = "http://localhost:3000,http://localhost:5173,http://127.0.0.1:3000"

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/airlynk"
    DATABASE_ECHO: bool = False

    # JWT
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    JWT_ALGORITHM: str = "HS256"

    # OTP
    OTP_EXPIRE_MINUTES: int = 10
    OTP_LENGTH: int = 6

    # Seat locking
    SEAT_LOCK_MINUTES: int = 15

    # Rate limiting
    RATE_LIMIT_DEFAULT: str = "100/minute"

    # Stripe
    STRIPE_SECRET_KEY: str = "sk_test_placeholder"
    STRIPE_WEBHOOK_SECRET: str = "whsec_placeholder"
    STRIPE_CURRENCY: str = "usd"

    # Gemini AI
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash"

    # Email
    EMAIL_PROVIDER: str = "console"  # console | resend | smtp
    RESEND_API_KEY: str = ""
    EMAIL_FROM: str = "AirLynk <noreply@airlynk.demo>"
    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_TLS: bool = True

    # Cloudinary / Storage
    CLOUDINARY_CLOUD_NAME: str = ""
    CLOUDINARY_API_KEY: str = ""
    CLOUDINARY_API_SECRET: str = ""
    USE_LOCAL_STORAGE: bool = True
    LOCAL_STORAGE_PATH: str = "storage"

    # Frontend URL (for email links)
    FRONTEND_URL: str = "http://localhost:3000"

    # Carbon footprint (kg CO2 per passenger-km, approximate)
    CARBON_KG_PER_KM_ECONOMY: float = 0.09
    CARBON_KG_PER_KM_PREMIUM: float = 0.12
    CARBON_KG_PER_KM_BUSINESS: float = 0.25
    CARBON_KG_PER_KM_FIRST: float = 0.40

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
