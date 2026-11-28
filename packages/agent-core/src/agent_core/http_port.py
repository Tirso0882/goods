"""The commerce port over HTTP: a typed client of `contracts/commerce-port.openapi.yaml`.

It authenticates with the agent's dedicated secret, never an admin key, and
calls only the port's two read operations.
"""

from typing import Any, NoReturn
from urllib.parse import quote
from uuid import UUID

import httpx
from pydantic import ValidationError

from agent_core.port import (
    GrantInvalidError,
    GuestOrderProof,
    Order,
    OrderNotFoundError,
    PortError,
    PortModel,
    PortUnavailableError,
    VerificationFailedError,
    VerificationGrant,
    VerificationLockedError,
    VerificationRequest,
)


class HttpCommercePort:
    """One call per request, no retries: the tool wrapper decides those."""

    def __init__(
        self,
        base_url: str,
        agent_secret: str,
        *,
        timeout_seconds: float = 5.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._headers = {"authorization": f"Bearer {agent_secret}"}
        self._timeout = timeout_seconds
        self._transport = transport

    async def verify_shopper(self, case_id: UUID, proof: GuestOrderProof) -> VerificationGrant:
        body = VerificationRequest(case_id=case_id, proof=proof).model_dump(mode="json")
        response = await self._send("POST", "/verifications", json=body)
        if response.status_code == httpx.codes.CREATED:
            return _parse(VerificationGrant, response)
        if response.status_code == httpx.codes.FORBIDDEN:
            raise VerificationFailedError("the proof didn't match")
        if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
            raise VerificationLockedError("verification is locked")
        _unexpected(response)

    async def get_order(self, order_number: str, grant: str) -> Order:
        response = await self._send(
            "GET",
            f"/orders/{quote(order_number, safe='')}",
            headers={"x-verification-grant": grant},
        )
        if response.status_code == httpx.codes.OK:
            return _parse(Order, response)
        if response.status_code == httpx.codes.FORBIDDEN:
            raise GrantInvalidError("the grant is missing, unknown or expired")
        if response.status_code == httpx.codes.NOT_FOUND:
            raise OrderNotFoundError("no order the grant covers has this number")
        _unexpected(response)

    async def _send(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                response = await client.request(
                    method,
                    f"{self._base_url}{path}",
                    json=json,
                    headers={**self._headers, **(headers or {})},
                )
        except (httpx.TimeoutException, httpx.NetworkError) as error:
            raise PortUnavailableError(f"{method} {path}: {type(error).__name__}") from error
        if response.status_code >= httpx.codes.INTERNAL_SERVER_ERROR:
            raise PortUnavailableError(f"{method} {path}: HTTP {response.status_code}")
        return response


def _parse[T: PortModel](model: type[T], response: httpx.Response) -> T:
    try:
        return model.model_validate_json(response.content)
    except ValidationError as error:
        raise PortError(f"the store's {model.__name__} doesn't match the contract") from error


def _unexpected(response: httpx.Response) -> NoReturn:
    # The body names the error code only; nothing in it is shown to the model.
    raise PortError(f"unexpected HTTP {response.status_code} from the commerce port")
