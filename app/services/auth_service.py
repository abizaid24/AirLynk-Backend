"""Authentication and user management service."""
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ConflictError, NotFoundError, UnauthorizedError, ValidationError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_otp,
    hash_password,
    verify_password,
)
from app.models.user import OTPVerification, RefreshToken, User
from app.schemas.user import (
    ResetPasswordRequest,
    TokenResponse,
    UserRegister,
    UserUpdate,
)
from app.utils.constants import OTPPurpose, UserRole


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def register(self, data: UserRegister) -> Tuple[User, str]:
        existing = await self.db.execute(select(User).where(User.email == data.email.lower()))
        if existing.scalar_one_or_none():
            raise ConflictError("Email already registered")

        user = User(
            full_name=data.full_name.strip(),
            email=data.email.lower(),
            hashed_password=hash_password(data.password),
            phone=data.phone,
            role=UserRole.USER.value,
            is_verified=False,
        )
        self.db.add(user)
        await self.db.flush()

        otp = await self._create_otp(user.email, OTPPurpose.EMAIL_VERIFICATION, user.id)
        return user, otp

    async def verify_email(self, email: str, otp_code: str) -> User:
        user = await self._get_user_by_email(email)
        await self._consume_otp(email, otp_code, OTPPurpose.EMAIL_VERIFICATION)
        user.is_verified = True
        await self.db.flush()
        return user

    async def login(self, email: str, password: str) -> Tuple[User, TokenResponse]:
        user = await self._get_user_by_email(email, raise_if_missing=False)
        if user is None or not user.hashed_password:
            raise UnauthorizedError("Invalid email or password")
        if not verify_password(password, user.hashed_password):
            raise UnauthorizedError("Invalid email or password")
        if not user.is_active or user.deleted_at is not None:
            raise UnauthorizedError("Account is deactivated")

        tokens = await self._issue_tokens(user)
        return user, tokens

    async def refresh(self, refresh_token: str) -> TokenResponse:
        try:
            payload = decode_token(refresh_token)
        except JWTError:
            raise UnauthorizedError("Invalid refresh token")

        if payload.get("type") != "refresh":
            raise UnauthorizedError("Invalid token type")

        jti = payload.get("jti")
        user_id = payload.get("sub")
        result = await self.db.execute(
            select(RefreshToken).where(
                RefreshToken.token_jti == jti,
                RefreshToken.is_revoked.is_(False),
            )
        )
        stored = result.scalar_one_or_none()
        if stored is None:
            raise UnauthorizedError("Refresh token revoked or unknown")

        exp = stored.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < datetime.now(timezone.utc):
            raise UnauthorizedError("Refresh token expired")

        user_result = await self.db.execute(
            select(User).where(User.id == user_id, User.is_active.is_(True))
        )
        user = user_result.scalar_one_or_none()
        if user is None:
            raise UnauthorizedError("User not found")

        # Rotate: revoke old, issue new
        stored.is_revoked = True
        return await self._issue_tokens(user)

    async def logout(self, refresh_token: str) -> None:
        try:
            payload = decode_token(refresh_token)
            jti = payload.get("jti")
            if jti:
                result = await self.db.execute(
                    select(RefreshToken).where(RefreshToken.token_jti == jti)
                )
                stored = result.scalar_one_or_none()
                if stored:
                    stored.is_revoked = True
                    await self.db.flush()
        except JWTError:
            pass  # Idempotent logout

    async def forgot_password(self, email: str) -> str:
        user = await self._get_user_by_email(email, raise_if_missing=False)
        # Always succeed to avoid email enumeration; only create OTP if user exists
        if user is None:
            return ""
        otp = await self._create_otp(user.email, OTPPurpose.PASSWORD_RESET, user.id)
        return otp

    async def reset_password(self, data: ResetPasswordRequest) -> User:
        user = await self._get_user_by_email(data.email)
        await self._consume_otp(data.email, data.otp_code, OTPPurpose.PASSWORD_RESET)
        user.hashed_password = hash_password(data.new_password)
        # Revoke all refresh tokens
        result = await self.db.execute(
            select(RefreshToken).where(
                RefreshToken.user_id == user.id, RefreshToken.is_revoked.is_(False)
            )
        )
        for token in result.scalars().all():
            token.is_revoked = True
        await self.db.flush()
        return user

    async def get_profile(self, user: User) -> User:
        return user

    async def update_profile(self, user: User, data: UserUpdate) -> User:
        updates = data.model_dump(exclude_unset=True)
        for key, value in updates.items():
            setattr(user, key, value)
        await self.db.flush()
        await self.db.refresh(user)
        return user

    async def soft_delete(self, user: User) -> None:
        user.deleted_at = datetime.now(timezone.utc)
        user.is_active = False
        result = await self.db.execute(
            select(RefreshToken).where(
                RefreshToken.user_id == user.id, RefreshToken.is_revoked.is_(False)
            )
        )
        for token in result.scalars().all():
            token.is_revoked = True
        await self.db.flush()

    async def create_guest(self, full_name: str, email: str, phone: Optional[str] = None) -> User:
        existing = await self.db.execute(select(User).where(User.email == email.lower()))
        user = existing.scalar_one_or_none()
        if user:
            return user
        user = User(
            full_name=full_name,
            email=email.lower(),
            phone=phone,
            role=UserRole.GUEST.value,
            is_guest=True,
            is_verified=False,
            hashed_password=None,
        )
        self.db.add(user)
        await self.db.flush()
        return user

    async def _issue_tokens(self, user: User) -> TokenResponse:
        access = create_access_token(
            user.id, extra_claims={"role": user.role, "email": user.email}
        )
        refresh = create_refresh_token(user.id)
        try:
            payload = decode_token(refresh)
            jti = payload["jti"]
            exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
        except JWTError as e:
            raise UnauthorizedError(f"Token generation failed: {e}")

        self.db.add(
            RefreshToken(
                user_id=user.id,
                token_jti=jti,
                expires_at=exp,
            )
        )
        await self.db.flush()
        return TokenResponse(
            access_token=access,
            refresh_token=refresh,
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    async def _create_otp(
        self, email: str, purpose: OTPPurpose, user_id: Optional[str] = None
    ) -> str:
        code = generate_otp()
        # In DEBUG, use fixed OTP for easy testing
        if settings.DEBUG:
            code = "123456"
        otp = OTPVerification(
            user_id=user_id,
            email=email.lower(),
            otp_code=code,
            purpose=purpose.value,
            expires_at=datetime.now(timezone.utc)
            + timedelta(minutes=settings.OTP_EXPIRE_MINUTES),
        )
        self.db.add(otp)
        await self.db.flush()
        return code

    async def _consume_otp(self, email: str, otp_code: str, purpose: OTPPurpose) -> None:
        result = await self.db.execute(
            select(OTPVerification)
            .where(
                OTPVerification.email == email.lower(),
                OTPVerification.otp_code == otp_code,
                OTPVerification.purpose == purpose.value,
                OTPVerification.is_used.is_(False),
            )
            .order_by(OTPVerification.created_at.desc())
        )
        otp = result.scalar_one_or_none()
        if otp is None:
            raise ValidationError("Invalid or expired OTP")
        exp = otp.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < datetime.now(timezone.utc):
            raise ValidationError("OTP has expired")
        otp.is_used = True
        await self.db.flush()

    async def _get_user_by_email(
        self, email: str, raise_if_missing: bool = True
    ) -> Optional[User]:
        result = await self.db.execute(
            select(User).where(
                User.email == email.lower(),
                User.deleted_at.is_(None),
            )
        )
        user = result.scalar_one_or_none()
        if user is None and raise_if_missing:
            raise NotFoundError("User not found")
        return user
