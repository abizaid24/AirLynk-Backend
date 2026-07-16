"""User profile and loyalty routes."""
from fastapi import APIRouter, Query
from sqlalchemy import select

from app.core.dependencies import CurrentUser, DbSession
from app.models.loyalty import LoyaltyTransaction
from app.schemas.user import (
    LoyaltySummary,
    LoyaltyTransactionResponse,
    MessageResponse,
    UserResponse,
    UserUpdate,
)
from app.services.auth_service import AuthService
from app.services.pricing_service import PricingService

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserResponse)
async def get_me(user: CurrentUser):
    return UserResponse.model_validate(user)


@router.put("/me", response_model=UserResponse)
async def update_me(data: UserUpdate, user: CurrentUser, db: DbSession):
    service = AuthService(db)
    updated = await service.update_profile(user, data)
    return UserResponse.model_validate(updated)


@router.delete("/me", response_model=MessageResponse)
async def delete_me(user: CurrentUser, db: DbSession):
    service = AuthService(db)
    await service.soft_delete(user)
    return MessageResponse(message="Account deleted (soft delete)")


@router.get("/me/loyalty", response_model=LoyaltySummary)
async def my_loyalty(
    user: CurrentUser,
    db: DbSession,
    limit: int = Query(20, ge=1, le=100),
):
    result = await db.execute(
        select(LoyaltyTransaction)
        .where(LoyaltyTransaction.user_id == user.id)
        .order_by(LoyaltyTransaction.created_at.desc())
        .limit(limit)
    )
    txs = list(result.scalars().all())
    next_tier, points_needed = PricingService.next_tier_info(user.loyalty_points)
    return LoyaltySummary(
        points=user.loyalty_points,
        tier=user.loyalty_tier,
        next_tier=next_tier,
        points_to_next_tier=points_needed,
        transactions=[LoyaltyTransactionResponse.model_validate(t) for t in txs],
    )
