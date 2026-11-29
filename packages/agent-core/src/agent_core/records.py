"""The agent's audit record: verification attempts, grants and tool executions."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import class_row
from psycopg.types.json import Jsonb

# `unavailable`: the store didn't answer, even after the retries. `error`: it
# answered outside its contract, such as refusing the agent secret.
VerificationOutcome = Literal["verified", "failed", "locked", "unavailable", "error"]
ExecutionStatus = Literal["pending", "succeeded", "failed", "unknown", "denied"]


@dataclass(frozen=True)
class Verification:
    id: UUID
    case_id: UUID
    correlation_id: UUID
    method: str
    scope: dict[str, Any]
    outcome: VerificationOutcome
    tier: str | None
    expires_at: datetime | None
    # Kept out of the repr, so a logged record never shows it.
    grant: str | None = field(repr=False)


@dataclass(frozen=True)
class ToolExecution:
    id: UUID
    case_id: UUID
    correlation_id: UUID
    tool: str
    status: ExecutionStatus
    arguments: dict[str, Any]
    result: dict[str, Any] | None
    attempts: int


class Records:
    """Reads and writes the audit record, one connection per call."""

    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    async def _connect(self) -> psycopg.AsyncConnection[tuple[object, ...]]:
        return await psycopg.AsyncConnection.connect(self._database_url)

    async def record_verification(
        self,
        *,
        case_id: UUID,
        correlation_id: UUID,
        order_number: str,
        outcome: VerificationOutcome,
        grant: str | None = None,
        expires_at: datetime | None = None,
    ) -> None:
        """One attempt. A verified one carries the grant, which covers one order."""
        async with await self._connect() as conn:
            await conn.execute(
                "INSERT INTO verifications (id, correlation_id, actor, case_id, method, scope,"
                ' outcome, tier, expires_at, "grant")'
                " VALUES (%s, %s, 'agent', %s, 'guest_order', %s, %s, %s, %s, %s)",
                (
                    uuid4(),
                    correlation_id,
                    case_id,
                    Jsonb({"type": "order", "order_number": order_number}),
                    outcome,
                    "read" if grant else None,
                    expires_at,
                    grant,
                ),
            )

    async def grant_for(self, case_id: UUID, order_number: str) -> str | None:
        """The newest unexpired grant on the case that covers this one order."""
        async with await self._connect() as conn:
            cursor = await conn.execute(
                'SELECT "grant" FROM verifications'
                " WHERE case_id = %s AND outcome = 'verified'"
                " AND scope ->> 'type' = 'order' AND scope ->> 'order_number' = %s"
                " AND expires_at > now()"
                " ORDER BY created_at DESC LIMIT 1",
                (case_id, order_number),
            )
            row = await cursor.fetchone()
        return None if row is None else str(row[0])

    async def verifications(self, case_id: UUID) -> list[Verification]:
        """The case's verification attempts, oldest first."""
        async with await self._connect() as conn:
            cursor = conn.cursor(row_factory=class_row(Verification))
            await cursor.execute(
                "SELECT id, case_id, correlation_id, method, scope, outcome, tier, expires_at,"
                ' "grant" FROM verifications WHERE case_id = %s ORDER BY created_at, id',
                (case_id,),
            )
            return await cursor.fetchall()

    async def record_execution(
        self,
        *,
        case_id: UUID,
        correlation_id: UUID,
        tool: str,
        status: ExecutionStatus,
        arguments: dict[str, Any],
        result: dict[str, Any] | None,
        attempts: int,
    ) -> None:
        """One tool call, with sanitized arguments and what the model was given."""
        async with await self._connect() as conn:
            await conn.execute(
                "INSERT INTO tool_executions (id, correlation_id, actor, status, case_id, tool,"
                " arguments, result, attempts)"
                " VALUES (%s, %s, 'agent', %s, %s, %s, %s, %s, %s)",
                (
                    uuid4(),
                    correlation_id,
                    status,
                    case_id,
                    tool,
                    Jsonb(arguments),
                    None if result is None else Jsonb(result),
                    attempts,
                ),
            )

    async def executions(self, case_id: UUID) -> list[ToolExecution]:
        """The case's tool calls, oldest first."""
        async with await self._connect() as conn:
            cursor = conn.cursor(row_factory=class_row(ToolExecution))
            await cursor.execute(
                "SELECT id, case_id, correlation_id, tool, status, arguments, result, attempts"
                " FROM tool_executions WHERE case_id = %s ORDER BY seq",
                (case_id,),
            )
            return await cursor.fetchall()
