"""Price alert routes."""
from fastapi import APIRouter, status
from sqlalchemy import func, select

from app.core.dependencies import CurrentUser, DbSession
from app.core.exceptions import NotFoundError
from app.models.price_alert import PriceAlert
from app.schemas.price_alert import PriceAlertCreate, PriceAlertList, PriceAlertResponse
from app.schemas.user import MessageResponse
from app.services.pricing_service import money

router = APIRouter(prefix="/price-alerts", tags=["Price Alerts"])


@router.post("", response_model=PriceAlertResponse, status_code=status.HTTP_201_CREATED)
async def create_alert(data: PriceAlertCreate, user: CurrentUser, db: DbSession):
    alert = PriceAlert(
        user_id=user.id,
        origin_code=data.origin_code.upper(),
        destination_code=data.destination_code.upper(),
        target_price=money(data.target_price),
        currency=data.currency,
        class_type=data.class_type,
        travel_date_from=data.travel_date_from,
        travel_date_to=data.travel_date_to,
        is_active=True,
    )
    db.add(alert)
    await db.flush()
    await db.refresh(alert)
    return PriceAlertResponse.model_validate(alert)


@router.get("", response_model=PriceAlertList)
async def list_alerts(user: CurrentUser, db: DbSession):
    result = await db.execute(
        select(PriceAlert)
        .where(PriceAlert.user_id == user.id)
        .order_by(PriceAlert.created_at.desc())
    )
    items = list(result.scalars().all())
    return PriceAlertList(
        items=[PriceAlertResponse.model_validate(a) for a in items],
        total=len(items),
    )


@router.delete("/{alert_id}", response_model=MessageResponse)
async def delete_alert(alert_id: str, user: CurrentUser, db: DbSession):
    result = await db.execute(
        select(PriceAlert).where(
            PriceAlert.id == alert_id, PriceAlert.user_id == user.id
        )
    )
    alert = result.scalar_one_or_none()
    if not alert:
        raise NotFoundError("Price alert not found")
    await db.delete(alert)
    await db.flush()
    return MessageResponse(message="Price alert removed")
