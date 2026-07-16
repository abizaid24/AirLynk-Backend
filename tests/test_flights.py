"""Flight search tests."""
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_search_flights(client: AsyncClient):
    resp = await client.get(
        "/api/v1/flights",
        params={"origin": "LHE", "destination": "DXB"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert data["total"] >= 1
    flight = data["items"][0]
    assert flight["flight_number"]
    assert flight["origin"]["iata_code"] == "LHE"
    assert len(flight["classes"]) >= 1


@pytest.mark.asyncio
async def test_flight_detail(client: AsyncClient):
    search = await client.get(
        "/api/v1/flights",
        params={"origin": "LHE", "destination": "DXB"},
    )
    flight_id = search.json()["items"][0]["id"]
    resp = await client.get(f"/api/v1/flights/{flight_id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == flight_id


@pytest.mark.asyncio
async def test_health(client: AsyncClient):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "healthy"
