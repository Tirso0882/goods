"""The commerce port, in the agent's terms (ADR 0019).

These types mirror `contracts/commerce-port.openapi.yaml`, the source of truth
for both sides. They carry the port's vocabulary only: the order number and
the port's own status lists, never a store platform's types or IDs. The port
has no operation that changes a store, so neither has this interface.
"""

from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

OrderStatus = Literal["processing", "shipped", "delivered", "canceled"]
AfterSale = Literal[
    "none", "return_in_progress", "returned", "exchanged", "replacement_sent", "partly_refunded"
]


class PortModel(BaseModel):
    """A contract schema: `additionalProperties: false`, and immutable."""

    # A field with a default is still always sent, so the contract requires it.
    model_config = ConfigDict(
        extra="forbid", frozen=True, json_schema_serialization_defaults_required=True
    )


class GuestOrderProof(PortModel):
    method: Literal["guest_order"] = "guest_order"
    email: str = Field(min_length=1, max_length=320)
    order_number: str = Field(min_length=1, max_length=32)
    postcode: str = Field(min_length=1, max_length=32)


class VerificationRequest(PortModel):
    case_id: UUID
    proof: GuestOrderProof


class OrderScope(PortModel):
    type: Literal["order"]
    order_number: str = Field(min_length=1, max_length=32)


class VerificationGrant(PortModel):
    # The opaque token. It is stored on the support case and never shown to the model.
    grant: str = Field(min_length=32, repr=False)
    case_id: UUID
    tier: Literal["read"]
    scope: OrderScope
    expires_at: datetime


class OrderItem(PortModel):
    title: str
    variant: str | None = None
    sku: str | None = None
    quantity: int = Field(ge=1)


class Tracking(PortModel):
    number: str
    url: str | None = None


class Order(PortModel):
    order_number: str = Field(min_length=1, max_length=32)
    placed_at: datetime
    status: OrderStatus
    after_sale: AfterSale
    items: list[OrderItem]
    shipping_method: str
    tracking: list[Tracking]


class PortError(RuntimeError):
    """The port answered outside its contract, or refused the agent itself."""


class PortUnavailableError(PortError):
    """The store did not answer in time, or could not answer. Worth a retry."""


class VerificationFailedError(PortError):
    """The proof didn't match. The same error whatever went wrong."""


class VerificationLockedError(PortError):
    """Too many failed attempts: verification is locked for the case or the email."""


class GrantInvalidError(PortError):
    """The grant is missing, unknown or expired."""


class OrderNotFoundError(PortError):
    """No order the grant covers has this number."""


class CommercePort(Protocol):
    """The port's two operations. Both read; neither changes the store."""

    async def verify_shopper(self, case_id: UUID, proof: GuestOrderProof) -> VerificationGrant:
        """A grant for the proven order.

        Raises `VerificationFailedError`, `VerificationLockedError` or
        `PortUnavailableError`.
        """
        ...

    async def get_order(self, order_number: str, grant: str) -> Order:
        """The order, if the grant covers it.

        Raises `GrantInvalidError`, `OrderNotFoundError` or `PortUnavailableError`.
        """
        ...
