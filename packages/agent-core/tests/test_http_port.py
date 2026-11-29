"""The port's HTTP client against the contract, with the store faked at the transport."""

import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
import yaml
from pydantic import BaseModel

from agent_core.http_port import HttpCommercePort
from agent_core.port import (
    GrantInvalidError,
    GuestOrderProof,
    Order,
    OrderItem,
    OrderNotFoundError,
    OrderScope,
    PortError,
    PortUnavailableError,
    Tracking,
    VerificationFailedError,
    VerificationGrant,
    VerificationLockedError,
    VerificationRequest,
)

CONTRACT = Path(__file__).parents[3] / "contracts" / "commerce-port.openapi.yaml"
SECRET = "agent-secret-0123456789abcdef0123"
GRANT = "g" * 43
ORDER = {
    "order_number": "1042",
    "placed_at": "2026-11-01T10:00:00Z",
    "status": "shipped",
    "after_sale": "none",
    "items": [{"title": "Silver ring", "variant": "Size 14", "sku": "RING-14", "quantity": 1}],
    "shipping_method": "InPost courier",
    "tracking": [{"number": "TRACK-1042", "url": None}],
}
PROOF = GuestOrderProof(email="anna@example.test", order_number="1042", postcode="00-950")


def contract_schemas() -> dict[str, Any]:
    schemas: dict[str, Any] = yaml.safe_load(CONTRACT.read_text())["components"]["schemas"]
    return schemas


@pytest.mark.parametrize(
    ("name", "model"),
    [
        ("VerificationRequest", VerificationRequest),
        ("GuestOrderProof", GuestOrderProof),
        ("VerificationGrant", VerificationGrant),
        ("OrderScope", OrderScope),
        ("Order", Order),
        ("OrderItem", OrderItem),
        ("Tracking", Tracking),
    ],
)
def test_each_type_has_the_fields_of_its_contract_schema(name: str, model: type[BaseModel]) -> None:
    schema = contract_schemas()[name]
    own = model.model_json_schema(mode="serialization")

    assert set(own["properties"]) == set(schema["properties"])
    assert set(own.get("required", [])) >= set(schema["required"])
    assert schema["additionalProperties"] is False
    assert own["additionalProperties"] is False


@pytest.mark.parametrize(
    ("name", "field"), [("OrderStatus", "status"), ("AfterSale", "after_sale")]
)
def test_the_status_lists_are_the_contracts(name: str, field: str) -> None:
    own = Order.model_json_schema()["properties"][field]

    assert set(own["enum"]) == set(contract_schemas()[name]["enum"])


def port(handler: Any) -> HttpCommercePort:
    return HttpCommercePort(
        "http://store.test/support/", SECRET, transport=httpx.MockTransport(handler)
    )


async def test_a_verification_sends_the_case_and_the_proof_with_the_agent_secret() -> None:
    case_id = uuid4()
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            201,
            json={
                "grant": GRANT,
                "case_id": str(case_id),
                "tier": "read",
                "scope": {"type": "order", "order_number": "1042"},
                "expires_at": "2026-11-28T12:30:00Z",
            },
        )

    grant = await port(handler).verify_shopper(case_id, PROOF)

    [request] = seen
    assert (request.method, str(request.url)) == ("POST", "http://store.test/support/verifications")
    assert request.headers["authorization"] == f"Bearer {SECRET}"
    assert json.loads(request.content) == {
        "case_id": str(case_id),
        "proof": {
            "method": "guest_order",
            "email": "anna@example.test",
            "order_number": "1042",
            "postcode": "00-950",
        },
    }
    assert grant.grant == GRANT
    assert grant.scope.order_number == "1042"


async def test_an_order_is_read_with_the_grant_in_its_header() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=ORDER)

    order = await port(handler).get_order("10/42", GRANT)

    [request] = seen
    assert request.method == "GET"
    assert request.url.raw_path == b"/support/orders/10%2F42"
    assert request.headers["x-verification-grant"] == GRANT
    assert request.headers["authorization"] == f"Bearer {SECRET}"
    assert order.tracking == [Tracking(number="TRACK-1042")]


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (403, VerificationFailedError),
        (429, VerificationLockedError),
        (401, PortError),
        (503, PortUnavailableError),
    ],
)
async def test_a_refused_verification_raises_its_error(status: int, error: type[Exception]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"code": "x", "message": "y"})

    with pytest.raises(error):
        await port(handler).verify_shopper(uuid4(), PROOF)


@pytest.mark.parametrize(
    ("status", "error"),
    [(403, GrantInvalidError), (404, OrderNotFoundError), (500, PortUnavailableError)],
)
async def test_a_refused_order_read_raises_its_error(status: int, error: type[Exception]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"code": "x", "message": "y"})

    with pytest.raises(error):
        await port(handler).get_order("1042", GRANT)


async def test_a_store_timeout_is_reported_as_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(PortUnavailableError):
        await port(handler).get_order("1042", GRANT)


async def test_an_order_outside_the_contract_is_refused() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={**ORDER, "email": "anna@example.test"})

    with pytest.raises(PortError):
        await port(handler).get_order("1042", GRANT)
