"""User / Auth Pydantic schemas."""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class UserRegister(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    phone: Optional[str] = Field(None, max_length=30)

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        if not any(c.isalpha() for c in v):
            raise ValueError("Password must contain at least one letter")
        return v


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class GuestCheckout(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    phone: Optional[str] = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class EmailVerifyRequest(BaseModel):
    email: EmailStr
    otp_code: str = Field(..., min_length=4, max_length=10)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    email: EmailStr
    otp_code: str
    new_password: str = Field(..., min_length=8, max_length=128)


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=150)
    phone: Optional[str] = Field(None, max_length=30)
    preferred_currency: Optional[str] = Field(None, min_length=3, max_length=3)
    preferred_language: Optional[str] = Field(None, max_length=10)
    date_of_birth: Optional[datetime] = None
    passport_number: Optional[str] = Field(None, max_length=50)
    nationality: Optional[str] = Field(None, max_length=100)
    profile_picture: Optional[str] = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email: EmailStr
    role: str
    phone: Optional[str] = None
    is_verified: bool
    is_active: bool
    is_guest: bool = False
    profile_picture: Optional[str] = None
    loyalty_points: int
    loyalty_tier: str
    preferred_currency: str
    preferred_language: str
    date_of_birth: Optional[datetime] = None
    passport_number: Optional[str] = None
    nationality: Optional[str] = None
    created_at: datetime


class LoyaltyTransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    points: int
    type: str
    description: Optional[str] = None
    balance_after: int
    created_at: datetime


class LoyaltySummary(BaseModel):
    points: int
    tier: str
    next_tier: Optional[str] = None
    points_to_next_tier: Optional[int] = None
    transactions: List[LoyaltyTransactionResponse] = []


class MessageResponse(BaseModel):
    success: bool = True
    message: str


class AdminUserStatusUpdate(BaseModel):
    is_active: bool
