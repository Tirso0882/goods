"""The agent's own records: verification attempts, grants, tool executions and turn usage."""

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
# How a turn ended. `ended`: a fixed reply from the tool wrapper, with the case
# still open. `abandoned`: cut short, such as by a cancelled request.
TurnOutcome = Literal[
    "answered", "ended", "handed_off", "budget_exceeded", "agent_failure", "abandoned"
]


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


@dataclass(frozen=True)
class TurnUsage:
    """What one turn used, as the eval report reads it."""

    id: UUID
    case_id: UUID
    correlation_id: UUID
    outcome: TurnOutcome
    # Every model call attempt, a failed one and a retry included.
    model_calls: int
    tool_calls: int
    input_tokens: int
    output_tokens: int
    latency_ms: int
    # What went wrong, by kind, such as "budget_exceeded:tool_calls".
    errors: list[str]


@dataclass(frozen=True)
class CaseSpend:
    """What a case has used so far, against its budgets."""

    turns: int
    tokens: int


class Records:
    """Reads and writes the agent's own records, one connection per call."""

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

    async def record_turn_usage(
        self,
        *,
        case_id: UUID,
        correlation_id: UUID,
        outcome: TurnOutcome,
        model_calls: int,
        tool_calls: int,
        input_tokens: int,
        output_tokens: int,
        latency_ms: int,
        errors: list[str],
    ) -> None:
        """One turn's usage record."""
        async with await self._connect() as conn:
            await conn.execute(
                "INSERT INTO turn_usage (id, correlation_id, actor, status, case_id, model_calls,"
                " tool_calls, input_tokens, output_tokens, latency_ms, errors)"
                " VALUES (%s, %s, 'agent', %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    uuid4(),
                    correlation_id,
                    outcome,
                    case_id,
                    model_calls,
                    tool_calls,
                    input_tokens,
                    output_tokens,
                    latency_ms,
                    Jsonb(errors),
                ),
            )

    async def turn_usage(self, case_id: UUID) -> list[TurnUsage]:
        """The case's usage records, oldest first."""
        async with await self._connect() as conn:
            cursor = conn.cursor(row_factory=class_row(TurnUsage))
            await cursor.execute(
                "SELECT id, case_id, correlation_id, status AS outcome, model_calls, tool_calls,"
                " input_tokens, output_tokens, latency_ms, errors"
                " FROM turn_usage WHERE case_id = %s ORDER BY seq",
                (case_id,),
            )
            return await cursor.fetchall()

    async def case_spend(self, case_id: UUID) -> CaseSpend:
        """The case's turns and tokens so far, summed from its usage records."""
        async with await self._connect() as conn:
            cursor = conn.cursor(row_factory=class_row(CaseSpend))
            await cursor.execute(
                "SELECT count(*) AS turns,"
                " coalesce(sum(input_tokens + output_tokens), 0)::bigint AS tokens"
                " FROM turn_usage WHERE case_id = %s",
                (case_id,),
            )
            spend = await cursor.fetchone()
        assert spend is not None  # noqa: S101 - an aggregate always returns a row
        return spend
