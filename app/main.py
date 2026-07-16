"""
AirLynk — Airline Booking Platform Backend
FastAPI + PostgreSQL + AI Assistant
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address

from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.database.connection import close_engine, init_engine
from app.database.init_db import create_tables, seed_database
from app.routers import (
    admin,
    ai_assistant,
    auth,
    flights,
    orders,
    payments,
    price_alerts,
    reviews,
    seats,
    users,
)
from app.scheduler import start_scheduler, stop_scheduler
from app.utils.logger import logger

limiter = Limiter(key_func=get_remote_address, default_limits=[settings.RATE_LIMIT_DEFAULT])


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting %s v%s [%s]", settings.APP_NAME, settings.APP_VERSION, settings.ENVIRONMENT)
    init_engine()
    try:
        await create_tables()
        await seed_database()
    except Exception as e:
        logger.error("DB init/seed failed (app will still start): %s", e)
    try:
        start_scheduler()
    except Exception as e:
        logger.warning("Scheduler failed to start: %s", e)
    yield
    stop_scheduler()
    await close_engine()
    logger.info("AirLynk shutdown complete")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Production-style Airline Booking Platform backend with unified Orders, "
        "DB-based seat locking, Stripe payments, loyalty, price alerts, and a "
        "Gemini AI Assistant that only answers via verified function calls."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins + ["*"] if settings.DEBUG else settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)

prefix = settings.API_V1_PREFIX
app.include_router(auth.router, prefix=prefix)
app.include_router(users.router, prefix=prefix)
app.include_router(flights.router, prefix=prefix)
app.include_router(orders.router, prefix=prefix)
app.include_router(seats.router, prefix=prefix)
app.include_router(payments.router, prefix=prefix)
app.include_router(price_alerts.router, prefix=prefix)
app.include_router(reviews.router, prefix=prefix)
app.include_router(ai_assistant.router, prefix=prefix)
app.include_router(admin.router, prefix=prefix)


@app.get("/", tags=["Health"])
async def root():
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "online",
        "docs": "/docs",
        "api": settings.API_V1_PREFIX,
    }


@app.get("/health", tags=["Health"])
@limiter.limit("30/minute")
async def health(request: Request):
    return {"status": "healthy", "environment": settings.ENVIRONMENT}


@app.get(f"{settings.API_V1_PREFIX}/health", tags=["Health"])
async def api_health():
    return {"status": "healthy", "service": "airlynk-api", "version": settings.APP_VERSION}
