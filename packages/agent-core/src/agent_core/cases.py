"""Support cases and their messages in the agent database.

The messages table is the only source of the conversation (ADR 0020): a turn
rebuilds the history from it, never from anything the caller sends.

A case is `open` between turns and `agent_working` during one. `handed_off`
and `resolved` are terminal: a message after them belongs to a new case. A
`failed` case is always handed off at once. An open case with no activity for
24 hours is resolved when its next message arrives; there is no background job
(docs/design.md, "Support case states").

One turn runs on a case at a time, under the case's lock in the database. A
second message while it is held is refused: there is no queue.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import class_row

from agent_core.handoff import HANDOFF_PRIORITY, HandoffPriority, HandoffReason

# apps/storefront/src/lib/chat/agent-answers.ts copies Role and CaseStatus by
# hand and rejects an answer with a value it doesn't list: a change here changes
# it too, or every chat answer reads as chat_unavailable.
Role = Literal["shopper", "agent", "system"]
CaseStatus = Literal[
    "open", "agent_working", "awaiting_approval", "handed_off", "failed", "resolved"
]


class CaseNotFoundError(LookupError):
    """No support case has this ID."""


# An open case with no activity for this long is resolved by its next message.
IDLE_HOURS = 24


class CaseNotOpenError(RuntimeError):
    """The case can't take a message now: a turn runs on it, and the agent is still answering."""

    def __init__(self, status: CaseStatus) -> None:
        super().__init__(f"the case is {status}")
        self.status = status


class CaseClosedError(RuntimeError):
    """The case is handed off or resolved: a new message needs a new case."""

    def __init__(self, status: CaseStatus) -> None:
        super().__init__(f"the case is {status}")
        self.status = status


@dataclass(frozen=True)
class Message:
    id: UUID
    role: Role
    content: str
    correlation_id: UUID
    created_at: datetime


@dataclass(frozen=True)
class BegunTurn:
    """A turn under way: the conversation to answer, or a reply already stored."""

    history: list[Message]
    answered: Message | None


@dataclass(frozen=True)
class SupportCase:
    id: UUID
    status: CaseStatus
    created_at: datetime
    last_activity_at: datetime
    # Set when the case is handed off.
    handoff_reason: HandoffReason | None
    handoff_priority: HandoffPriority | None
    complaint: bool


@dataclass(frozen=True)
class HandedOffCase:
    """A case waiting for a person, as the operator lists them."""

    id: UUID
    reason: HandoffReason
    priority: HandoffPriority
    complaint: bool
    handed_off_at: datetime


class SupportCases:
    """Reads and writes cases and messages, one connection per call."""

    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    async def _connect(self) -> psycopg.AsyncConnection[tuple[object, ...]]:
        return await psycopg.AsyncConnection.connect(self._database_url)

    @asynccontextmanager
    async def turn_lock(self, case_id: UUID) -> AsyncIterator[None]:
        """Holds the case's lock for one turn, or raises `CaseNotOpenError` while a turn holds it.

        A Postgres advisory lock, on a connection of its own for as long as
        the turn runs. It goes with the connection, so a turn whose process
        dies never leaves its case locked. Inside it, a case still marked
        `agent_working` is one such turn's leftover, and takes the message.
        """
        async with await psycopg.AsyncConnection.connect(
            self._database_url, autocommit=True
        ) as conn:
            cursor = await conn.execute("SELECT pg_try_advisory_lock(%s)", (_lock_key(case_id),))
            row = await cursor.fetchone()
            if not (row and row[0]):
                raise CaseNotOpenError("agent_working")
            # Closing the connection releases the lock.
            yield

    async def create(self, correlation_id: UUID) -> UUID:
        """A new open case, created by the shopper's first message."""
        case_id = uuid4()
        async with await self._connect() as conn:
            await conn.execute(
                "INSERT INTO support_cases (id, correlation_id, actor, status)"
                " VALUES (%s, %s, 'shopper', 'open')",
                (case_id, correlation_id),
            )
        return case_id

    async def get(self, case_id: UUID) -> SupportCase:
        async with await self._connect() as conn:
            cursor = conn.cursor(row_factory=class_row(SupportCase))
            await cursor.execute(
                "SELECT id, status, created_at, last_activity_at, handoff_reason,"
                " handoff_priority, complaint FROM support_cases WHERE id = %s",
                (case_id,),
            )
            case = await cursor.fetchone()
        if case is None:
            raise CaseNotFoundError(case_id)
        return case

    async def messages(self, case_id: UUID) -> list[Message]:
        """The case's conversation, oldest first."""
        await self.get(case_id)
        async with await self._connect() as conn:
            return await self._history(conn, case_id)

    async def begin_turn(
        self, case_id: UUID, content: str, correlation_id: UUID, *, retry: bool = False
    ) -> BegunTurn:
        """Stores the shopper's message and marks the case `agent_working`.

        With `retry`, the shopper is sending again a message whose reply they
        never saw, so it is stored only if it never arrived. If it was
        answered, the stored reply is returned and the case is left as it was,
        even if that reply closed it.

        Called under `turn_lock`. Raises `CaseClosedError` when the case is
        closed, or has been idle so long that this message resolves it.
        """
        async with await self._connect() as conn:
            status, idle = await self._lock(conn, case_id)
            last, before_last = await self._last_two(conn, case_id)
            if (
                retry
                and last
                and before_last
                and last.role == "agent"
                and before_last.role == "shopper"
                and before_last.content == content
            ):
                return BegunTurn(history=[], answered=last)
            if status == "open" and idle:
                await self._close(conn, case_id, "resolved", "inactive")
                status = "resolved"
            if status != "open":
                # Committed first, so an idle case stays resolved.
                await conn.commit()
                raise CaseClosedError(status)
            if not (retry and last and last.role == "shopper" and last.content == content):
                # Unless it arrived and failed, and is now answered again.
                await self._insert(conn, case_id, "shopper", content, correlation_id)
            await self._set_status(conn, case_id, "agent_working")
            history = await self._history(conn, case_id)
        return BegunTurn(history=history, answered=None)

    async def finish_turn(self, case_id: UUID, reply: str, correlation_id: UUID) -> Message:
        """Stores the agent's reply and returns the case to `open`."""
        async with await self._connect() as conn:
            message = await self._insert(conn, case_id, "agent", reply, correlation_id)
            await self._set_status(conn, case_id, "open")
        return message

    async def hand_off_turn(
        self, case_id: UUID, reason: HandoffReason, reply: str, correlation_id: UUID
    ) -> Message:
        """Ends the turn by handing the case off, with the shopper's fixed reply."""
        async with await self._connect() as conn:
            return await self._hand_off(conn, case_id, reason, reply, correlation_id)

    async def fail_turn(
        self, case_id: UUID, reason: HandoffReason, reply: str, correlation_id: UUID
    ) -> Message:
        """Marks the case `failed`, then hands it off: a failed case never just disappears."""
        async with await self._connect() as conn:
            await self._set_status(conn, case_id, "failed")
            return await self._hand_off(conn, case_id, reason, reply, correlation_id)

    async def abandon_turn(self, case_id: UUID) -> None:
        """Returns the case to `open` after a turn cut short, such as by a cancelled request.

        Its message stays, for a retry. A case the turn never marked
        `agent_working`, or already moved on from it, is left as it is.
        """
        async with await self._connect() as conn:
            await conn.execute(
                "UPDATE support_cases SET status = 'open', updated_at = now()"
                " WHERE id = %s AND status = 'agent_working'",
                (case_id,),
            )

    async def request_handoff(
        self, case_id: UUID, reason: HandoffReason, reply: str, correlation_id: UUID
    ) -> tuple[CaseStatus, Message]:
        """Hands an open case off outside a turn, as the shopper asked.

        On a case already handed off it changes nothing and returns the last
        reply. Called under `turn_lock`. Raises `CaseClosedError` on a
        resolved case.
        """
        async with await self._connect() as conn:
            status, _ = await self._lock(conn, case_id)
            if status == "handed_off":
                # Already with a person: its reason and priority stay as they are,
                # so a press of the button never makes a P1 case look like a P3.
                last, _ = await self._last_two(conn, case_id)
                if last is not None:
                    return status, last
            if status != "open":
                raise CaseClosedError(status)
            message = await self._hand_off(conn, case_id, reason, reply, correlation_id)
        return "handed_off", message

    async def handed_off(self) -> list[HandedOffCase]:
        """Every case waiting for a person: the most urgent first, then the oldest."""
        async with await self._connect() as conn:
            cursor = conn.cursor(row_factory=class_row(HandedOffCase))
            await cursor.execute(
                "SELECT id, handoff_reason AS reason, handoff_priority AS priority, complaint,"
                " closed_at AS handed_off_at FROM support_cases"
                " WHERE status = 'handed_off' ORDER BY handoff_priority, closed_at, id"
            )
            return await cursor.fetchall()

    @staticmethod
    async def _lock(
        conn: psycopg.AsyncConnection[tuple[object, ...]], case_id: UUID
    ) -> tuple[CaseStatus, bool]:
        """Locks the case's row for this transaction: its status, and whether it has gone idle.

        Called under `turn_lock`.
        """
        cursor = await conn.execute(
            "SELECT status, last_activity_at < now() - make_interval(hours => %s)"
            " FROM support_cases WHERE id = %s FOR UPDATE",
            (IDLE_HOURS, case_id),
        )
        row = await cursor.fetchone()
        if row is None:
            raise CaseNotFoundError(case_id)
        status: CaseStatus = row[0]  # type: ignore[assignment]  # the table's CHECK holds it to CaseStatus
        if status == "agent_working":
            # The turn lock is ours, so the turn that set this died with its process.
            status = "open"
        return status, bool(row[1])

    async def _hand_off(
        self,
        conn: psycopg.AsyncConnection[tuple[object, ...]],
        case_id: UUID,
        reason: HandoffReason,
        reply: str,
        correlation_id: UUID,
    ) -> Message:
        message = await self._insert(conn, case_id, "agent", reply, correlation_id)
        await conn.execute(
            "UPDATE support_cases SET handoff_reason = %s, handoff_priority = %s,"
            " complaint = complaint OR %s WHERE id = %s",
            (reason, HANDOFF_PRIORITY[reason], reason == "complaint", case_id),
        )
        await self._close(conn, case_id, "handed_off", reason)
        return message

    @staticmethod
    async def _close(
        conn: psycopg.AsyncConnection[tuple[object, ...]],
        case_id: UUID,
        status: CaseStatus,
        close_reason: str,
    ) -> None:
        # The activity stays as it was: closing a case is not the shopper's doing.
        await conn.execute(
            "UPDATE support_cases SET status = %s, closed_at = now(), close_reason = %s,"
            " updated_at = now() WHERE id = %s",
            (status, close_reason, case_id),
        )

    @staticmethod
    async def _history(
        conn: psycopg.AsyncConnection[tuple[object, ...]], case_id: UUID
    ) -> list[Message]:
        cursor = conn.cursor(row_factory=class_row(Message))
        await cursor.execute(
            "SELECT id, role, content, correlation_id, created_at"
            " FROM messages WHERE case_id = %s ORDER BY seq",
            (case_id,),
        )
        return await cursor.fetchall()

    @staticmethod
    async def _last_two(
        conn: psycopg.AsyncConnection[tuple[object, ...]], case_id: UUID
    ) -> tuple[Message | None, Message | None]:
        """The case's last message and the one before it, if there are any."""
        cursor = conn.cursor(row_factory=class_row(Message))
        await cursor.execute(
            "SELECT id, role, content, correlation_id, created_at"
            " FROM messages WHERE case_id = %s ORDER BY seq DESC LIMIT 2",
            (case_id,),
        )
        rows = await cursor.fetchall()
        return (rows[0] if rows else None, rows[1] if len(rows) > 1 else None)

    @staticmethod
    async def _insert(
        conn: psycopg.AsyncConnection[tuple[object, ...]],
        case_id: UUID,
        role: Role,
        content: str,
        correlation_id: UUID,
    ) -> Message:
        cursor = conn.cursor(row_factory=class_row(Message))
        await cursor.execute(
            "INSERT INTO messages (id, case_id, role, content, correlation_id, actor)"
            " VALUES (%s, %s, %s, %s, %s, %s)"
            " RETURNING id, role, content, correlation_id, created_at",
            # Until operators write messages, each role is its own actor.
            (uuid4(), case_id, role, content, correlation_id, role),
        )
        message = await cursor.fetchone()
        assert message is not None  # noqa: S101 - INSERT ... RETURNING returns a row
        return message

    @staticmethod
    async def _set_status(
        conn: psycopg.AsyncConnection[tuple[object, ...]], case_id: UUID, status: CaseStatus
    ) -> None:
        await conn.execute(
            "UPDATE support_cases"
            " SET status = %s, updated_at = now(), last_activity_at = now() WHERE id = %s",
            (status, case_id),
        )


def _lock_key(case_id: UUID) -> int:
    """The case's advisory lock key: the first 64 bits of its ID, as Postgres's signed bigint."""
    return int.from_bytes(case_id.bytes[:8], signed=True)
