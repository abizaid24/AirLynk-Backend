"""AI assistant — rule-based path with real DB function calls."""
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_ai_help(client: AsyncClient):
    resp = await client.post(
        "/api/v1/ai/chat",
        json={"message": "Hello, what can you do?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["session_id"]
    assert "AirLynk" in data["reply"] or "flight" in data["reply"].lower()


@pytest.mark.asyncio
async def test_ai_search_flights(client: AsyncClient):
    resp = await client.post(
        "/api/v1/ai/chat",
        json={"message": "Find flights from LHE to DXB"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert any(fc["name"] == "search_flights" for fc in data["function_calls"])
    assert "AL" in data["reply"] or "flight" in data["reply"].lower()


@pytest.mark.asyncio
async def test_ai_fare_rules(client: AsyncClient):
    resp = await client.post(
        "/api/v1/ai/chat",
        json={"message": "What are the business class fare rules?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert any(fc["name"] == "explain_fare_rules" for fc in data["function_calls"])


@pytest.mark.asyncio
async def test_ai_history(client: AsyncClient):
    chat = await client.post(
        "/api/v1/ai/chat",
        json={"message": "Baggage allowance for economy"},
    )
    session_id = chat.json()["session_id"]
    hist = await client.get(f"/api/v1/ai/history/{session_id}")
    assert hist.status_code == 200
    assert len(hist.json()["messages"]) >= 2

    cleared = await client.delete(f"/api/v1/ai/history/{session_id}")
    assert cleared.status_code == 200
