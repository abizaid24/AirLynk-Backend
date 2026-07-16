"""Reviews & ratings."""
from fastapi import APIRouter, Query, status
from sqlalchemy import func, select

from app.core.dependencies import CurrentUser, DbSession
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.flight import Flight
from app.models.review import Review
from app.models.user import User
from app.schemas.review import ReviewCreate, ReviewListResponse, ReviewResponse

router = APIRouter(tags=["Reviews"])


@router.post("/reviews", response_model=ReviewResponse, status_code=status.HTTP_201_CREATED)
async def submit_review(data: ReviewCreate, user: CurrentUser, db: DbSession):
    flight = (
        await db.execute(select(Flight).where(Flight.id == data.flight_id))
    ).scalar_one_or_none()
    if not flight:
        raise NotFoundError("Flight not found")

    existing = (
        await db.execute(
            select(Review).where(
                Review.user_id == user.id, Review.flight_id == data.flight_id
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise ConflictError("You already reviewed this flight")

    review = Review(
        user_id=user.id,
        flight_id=data.flight_id,
        booking_id=data.booking_id,
        rating=data.rating,
        comment=data.comment,
        service_rating=data.service_rating,
        comfort_rating=data.comfort_rating,
        value_rating=data.value_rating,
    )
    db.add(review)
    await db.flush()
    await db.refresh(review)
    return ReviewResponse(
        id=review.id,
        user_id=review.user_id,
        flight_id=review.flight_id,
        rating=review.rating,
        comment=review.comment,
        service_rating=review.service_rating,
        comfort_rating=review.comfort_rating,
        value_rating=review.value_rating,
        created_at=review.created_at,
        user_name=user.full_name,
    )


@router.get("/flights/{flight_id}/reviews", response_model=ReviewListResponse)
async def list_reviews(
    flight_id: str,
    db: DbSession,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    flight = (
        await db.execute(select(Flight).where(Flight.id == flight_id))
    ).scalar_one_or_none()
    if not flight:
        raise NotFoundError("Flight not found")

    avg = (
        await db.execute(
            select(func.avg(Review.rating)).where(
                Review.flight_id == flight_id, Review.is_visible.is_(True)
            )
        )
    ).scalar()
    total = (
        await db.execute(
            select(func.count()).select_from(Review).where(
                Review.flight_id == flight_id, Review.is_visible.is_(True)
            )
        )
    ).scalar() or 0

    result = await db.execute(
        select(Review, User.full_name)
        .join(User, User.id == Review.user_id)
        .where(Review.flight_id == flight_id, Review.is_visible.is_(True))
        .order_by(Review.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = []
    for review, name in result.all():
        items.append(
            ReviewResponse(
                id=review.id,
                user_id=review.user_id,
                flight_id=review.flight_id,
                rating=review.rating,
                comment=review.comment,
                service_rating=review.service_rating,
                comfort_rating=review.comfort_rating,
                value_rating=review.value_rating,
                created_at=review.created_at,
                user_name=name,
            )
        )
    return ReviewListResponse(
        items=items, average_rating=float(avg or 0), total=total
    )
