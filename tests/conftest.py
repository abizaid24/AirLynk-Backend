"""Pytest fixtures — uses SQLite for isolated unit tests when PG unavailable,
or the configured DATABASE_URL when AIRLYNK_TEST_DB=1.
"""
import asyncio
import os
from typing import AsyncGenerator, Generator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Force test env before app imports
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("DEBUG", "true")
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production")
os.environ.setdefault("STRIPE_SECRET_KEY", "sk_test_placeholder")
os.environ.setdefault("EMAIL_PROVIDER", "console")
os.environ.setdefault("GEMINI_API_KEY", "")

# Prefer SQLite for fast local tests
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "sqlite+aiosqlite:///:memory:",
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

from app.core.config import get_settings

get_settings.cache_clear()

from app.database.connection import Base, get_db
from app.main import app
from app.models import *  # noqa: F401,F403


@pytest.fixture(scope="session")
def event_loop() -> Generator:
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def db_engine():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(db_engine) -> AsyncGenerator[AsyncSession, None]:
    session_factory = async_sessionmaker(
        bind=db_engine, class_=AsyncSession, expire_on_commit=False
    )
    async with session_factory() as session:
        yield session


@pytest_asyncio.fixture(scope="function")
async def client(db_engine) -> AsyncGenerator[AsyncClient, None]:
    session_factory = async_sessionmaker(
        bind=db_engine, class_=AsyncSession, expire_on_commit=False
    )

    async def override_get_db():
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db

    # Seed minimal data for tests
    from app.database.init_db import SEED_AIRPORTS
    from app.models.flight import Airport
    from app.models.user import User
    from app.core.security import hash_password
    from app.utils.constants import UserRole
    from datetime import datetime, timedelta, timezone
    from app.models.flight import Flight, FlightClass
    from app.services.pricing_service import money
    from app.utils.constants import FARE_MULTIPLIERS, DEFAULT_SEATS_PER_CLASS, BAGGAGE_ALLOWANCE_KG

    async with session_factory() as session:
        for a in SEED_AIRPORTS[:4]:
            session.add(Airport(**a))
        session.add(
            User(
                full_name="Test Admin",
                email="admin@test.com",
                hashed_password=hash_password("Admin@12345"),
                role=UserRole.ADMIN.value,
                is_verified=True,
            )
        )
        session.add(
            User(
                full_name="Test User",
                email="user@test.com",
                hashed_password=hash_password("User@12345"),
                role=UserRole.USER.value,
                is_verified=True,
                loyalty_points=1000,
            )
        )
        await session.flush()
        airports = (await session.execute(__import__("sqlalchemy").select(Airport))).scalars().all()
        by_code = {a.iata_code: a for a in airports}
        if "LHE" in by_code and "DXB" in by_code:
            dep = datetime.now(timezone.utc) + timedelta(days=3)
            flight = Flight(
                flight_number="ALTEST1",
                origin_id=by_code["LHE"].id,
                destination_id=by_code["DXB"].id,
                departure_time=dep,
                arrival_time=dep + timedelta(hours=3.5),
                base_price=money(200),
                distance_km=1950,
                carbon_kg_per_passenger=175.5,
            )
            session.add(flight)
            await session.flush()
            for fc_type, mult in FARE_MULTIPLIERS.items():
                total = DEFAULT_SEATS_PER_CLASS[fc_type]
                session.add(
                    FlightClass(
                        flight_id=flight.id,
                        class_type=fc_type.value,
                        total_seats=total,
                        available_seats=total,
                        price_multiplier=mult,
                        current_price=money(200 * mult),
                        baggage_kg=BAGGAGE_ALLOWANCE_KG[fc_type],
                    )
                )
        await session.commit()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def auth_headers(client: AsyncClient) -> dict:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "user@test.com", "password": "User@12345"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["tokens"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def admin_headers(client: AsyncClient) -> dict:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.com", "password": "Admin@12345"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["tokens"]["access_token"]
    return {"Authorization": f"Bearer {token}"}
