"""Order creation, payment demo confirm, cancel."""
import pytest
from httpx import AsyncClient


async def _first_flight_and_class(client: AsyncClient):
    search = await client.get(
        "/api/v1/flights",
        params={"origin": "LHE", "destination": "DXB"},
    )
    flight = search.json()["items"][0]
    economy = next(c for c in flight["classes"] if c["class_type"] == "economy")
    return flight["id"], economy["id"]


@pytest.mark.asyncio
async def test_create_order_guest(client: AsyncClient):
    flight_id, class_id = await _first_flight_and_class(client)
    resp = await client.post(
        "/api/v1/orders",
        json={
            "legs": [
                {
                    "flight_id": flight_id,
                    "class_id": class_id,
                    "passengers": [
                        {
                            "full_name": "Guest Passenger",
                            "passport_no": "AB1234567",
                            "passenger_type": "adult",
                        }
                    ],
                }
            ],
            "ancillaries": [{"type": "baggage", "quantity": 1}],
            "guest_email": "guest@example.com",
            "guest_name": "Guest Passenger",
        },
    )
    assert resp.status_code == 201, resp.text
    order = resp.json()
    assert order["order_reference"].startswith("AL")
    assert order["status"] == "pending_payment"
    assert float(order["total_amount"]) > 0
    assert len(order["bookings"]) == 1
    assert order["bookings"][0]["pnr_code"]
    assert len(order["ancillary_services"]) == 1
    return order


@pytest.mark.asyncio
async def test_order_pay_and_ticket(client: AsyncClient, auth_headers: dict):
    flight_id, class_id = await _first_flight_and_class(client)
    create = await client.post(
        "/api/v1/orders",
        headers=auth_headers,
        json={
            "legs": [
                {
                    "flight_id": flight_id,
                    "class_id": class_id,
                    "passengers": [{"full_name": "Test User", "passenger_type": "adult"}],
                }
            ],
        },
    )
    assert create.status_code == 201, create.text
    order_id = create.json()["id"]

    intent = await client.post(
        "/api/v1/payments/create-intent",
        headers=auth_headers,
        json={"order_id": order_id},
    )
    assert intent.status_code == 200
    assert intent.json()["demo_mode"] is True

    confirm = await client.post(
        "/api/v1/payments/demo-confirm",
        headers=auth_headers,
        json={"order_id": order_id},
    )
    assert confirm.status_code == 200
    assert confirm.json()["status"] == "succeeded"

    detail = await client.get(f"/api/v1/orders/{order_id}", headers=auth_headers)
    assert detail.json()["status"] == "confirmed"

    ticket = await client.get(f"/api/v1/orders/{order_id}/ticket", headers=auth_headers)
    assert ticket.status_code == 200
    assert ticket.headers["content-type"] == "application/pdf"
    assert ticket.content[:4] == b"%PDF"


@pytest.mark.asyncio
async def test_cancel_order(client: AsyncClient, auth_headers: dict):
    flight_id, class_id = await _first_flight_and_class(client)
    create = await client.post(
        "/api/v1/orders",
        headers=auth_headers,
        json={
            "legs": [
                {
                    "flight_id": flight_id,
                    "class_id": class_id,
                    "passengers": [{"full_name": "Cancel Me", "passenger_type": "adult"}],
                }
            ],
        },
    )
    order_id = create.json()["id"]
    cancel = await client.patch(
        f"/api/v1/orders/{order_id}/cancel",
        headers=auth_headers,
        json={"reason": "Changed plans"},
    )
    assert cancel.status_code == 200
    assert cancel.json()["status"] in ("cancelled", "refunded")
