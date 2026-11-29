"""A commerce port held in memory, for tests: no store, no network.

It follows the contract's rules: the proof's normalization, one grant per
order and case, the identical error for an unknown and a foreign order, and a
lock after 5 failed attempts on a case. It keeps every call, so a test can
check exactly what reached the store.
"""

import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID

from agent_core.port import (
    GrantInvalidError,
    GuestOrderProof,
    Order,
    OrderNotFoundError,
    OrderScope,
    PortError,
    PortUnavailableError,
    VerificationFailedError,
    VerificationGrant,
    VerificationLockedError,
)

MAX_FAILED_ATTEMPTS = 5


@dataclass(frozen=True)
class FakeOrder:
    order: Order
    email: str
    postcode: str


@dataclass(frozen=True)
class OrderCall:
    order_number: str
    grant: str


@dataclass
class FakeCommercePort:
    orders: list[FakeOrder] = field(default_factory=list)
    # The next this many calls time out, whatever they are.
    timeouts: int = 0
    # Every call is refused as if the agent secret were wrong.
    refuses_agent: bool = False
    verifications: list[tuple[UUID, GuestOrderProof]] = field(default_factory=list)
    order_calls: list[OrderCall] = field(default_factory=list)
    # Every grant issued, with the case and order it covers.
    grants: dict[str, tuple[UUID, str]] = field(default_factory=dict)
    _failures: dict[UUID, int] = field(default_factory=dict)

    def _maybe_time_out(self) -> None:
        if self.refuses_agent:
            raise PortError("the fake store refused the agent secret")
        if self.timeouts > 0:
            self.timeouts -= 1
            raise PortUnavailableError("the fake store timed out")

    async def verify_shopper(self, case_id: UUID, proof: GuestOrderProof) -> VerificationGrant:
        self._maybe_time_out()
        self.verifications.append((case_id, proof))
        if self._failures.get(case_id, 0) >= MAX_FAILED_ATTEMPTS:
            raise VerificationLockedError("verification is locked")
        match = next(
            (
                o
                for o in self.orders
                if o.order.order_number == proof.order_number
                and o.email.casefold() == proof.email.casefold()
                and _postcode(o.postcode) == _postcode(proof.postcode)
            ),
            None,
        )
        if match is None:
            self._failures[case_id] = self._failures.get(case_id, 0) + 1
            raise VerificationFailedError("the proof didn't match")
        grant = secrets.token_urlsafe(32)
        self.grants[grant] = (case_id, proof.order_number)
        return VerificationGrant(
            grant=grant,
            case_id=case_id,
            tier="read",
            scope=OrderScope(type="order", order_number=proof.order_number),
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )

    async def get_order(self, order_number: str, grant: str) -> Order:
        self._maybe_time_out()
        self.order_calls.append(OrderCall(order_number, grant))
        if grant not in self.grants:
            raise GrantInvalidError("the grant is missing, unknown or expired")
        _, covered = self.grants[grant]
        found = next((o for o in self.orders if o.order.order_number == order_number), None)
        if covered != order_number or found is None:
            raise OrderNotFoundError("no order the grant covers has this number")
        return found.order


def _postcode(value: str) -> str:
    return value.replace(" ", "").replace("-", "").casefold()
