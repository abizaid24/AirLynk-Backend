"""Authentication routes."""
from fastapi import APIRouter, BackgroundTasks, status

from app.core.dependencies import CurrentUser, DbSession
from app.schemas.user import (
    EmailVerifyRequest,
    ForgotPasswordRequest,
    MessageResponse,
    RefreshTokenRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserLogin,
    UserRegister,
    UserResponse,
)
from app.services.auth_service import AuthService
from app.services.email_service import EmailService

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=dict, status_code=status.HTTP_201_CREATED)
async def register(
    data: UserRegister,
    db: DbSession,
    background_tasks: BackgroundTasks,
):
    service = AuthService(db)
    user, otp = await service.register(data)
    background_tasks.add_task(EmailService.otp_email, user.email, otp, "email_verification")
    return {
        "success": True,
        "message": "Registration successful. Please verify your email with the OTP sent.",
        "user": UserResponse.model_validate(user),
        "debug_otp": otp if True else None,  # visible in demo; strip in hard production if desired
    }


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(data: EmailVerifyRequest, db: DbSession):
    service = AuthService(db)
    await service.verify_email(data.email, data.otp_code)
    return MessageResponse(message="Email verified successfully")


@router.post("/login", response_model=dict)
async def login(data: UserLogin, db: DbSession):
    service = AuthService(db)
    user, tokens = await service.login(data.email, data.password)
    return {
        "success": True,
        "user": UserResponse.model_validate(user),
        "tokens": tokens,
    }


@router.post("/refresh", response_model=TokenResponse)
async def refresh(data: RefreshTokenRequest, db: DbSession):
    service = AuthService(db)
    return await service.refresh(data.refresh_token)


@router.post("/logout", response_model=MessageResponse)
async def logout(data: RefreshTokenRequest, db: DbSession):
    service = AuthService(db)
    await service.logout(data.refresh_token)
    return MessageResponse(message="Logged out successfully")


@router.post("/forgot-password", response_model=MessageResponse)
async def forgot_password(
    data: ForgotPasswordRequest,
    db: DbSession,
    background_tasks: BackgroundTasks,
):
    service = AuthService(db)
    otp = await service.forgot_password(data.email)
    if otp:
        background_tasks.add_task(EmailService.otp_email, data.email, otp, "password_reset")
    return MessageResponse(
        message="If the email exists, a password reset OTP has been sent."
    )


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(data: ResetPasswordRequest, db: DbSession):
    service = AuthService(db)
    await service.reset_password(data)
    return MessageResponse(message="Password updated successfully")
