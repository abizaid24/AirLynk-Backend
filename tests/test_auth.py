"""Auth module tests."""
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_register_and_verify(client: AsyncClient):
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "New Flyer",
            "email": "newflyer@example.com",
            "password": "Secure1pass",
            "phone": "+923001112233",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["success"] is True
    assert body["user"]["email"] == "newflyer@example.com"
    otp = body.get("debug_otp") or "123456"

    verify = await client.post(
        "/api/v1/auth/verify-email",
        json={"email": "newflyer@example.com", "otp_code": otp},
    )
    assert verify.status_code == 200


@pytest.mark.asyncio
async def test_login_success(client: AsyncClient):
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "user@test.com", "password": "User@12345"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data["tokens"]
    assert "refresh_token" in data["tokens"]


@pytest.mark.asyncio
async def test_login_invalid(client: AsyncClient):
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "user@test.com", "password": "wrongpassword"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_refresh_token(client: AsyncClient):
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "user@test.com", "password": "User@12345"},
    )
    refresh = login.json()["tokens"]["refresh_token"]
    resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh},
    )
    assert resp.status_code == 200
    assert "access_token" in resp.json()


@pytest.mark.asyncio
async def test_me_profile(client: AsyncClient, auth_headers: dict):
    resp = await client.get("/api/v1/users/me", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["email"] == "user@test.com"


@pytest.mark.asyncio
async def test_duplicate_register(client: AsyncClient):
    payload = {
        "full_name": "Dup",
        "email": "user@test.com",
        "password": "Secure1pass",
    }
    resp = await client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 409
