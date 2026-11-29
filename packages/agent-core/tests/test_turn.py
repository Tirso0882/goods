"""One turn through the core: a shopper message in, the agent's reply out.

The model is scripted and the database is a throwaway one, so these run the
real loop and the real persistence with no model call.
"""

from uuid import uuid4

import psycopg
import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from agent_core import (
    AGENT_FAILURE_REPLY,
    CaseNotFoundError,
    FakeCommercePort,
    ScriptedChatModel,
    SupportAgent,
)


async def test_opening_a_case_returns_the_scripted_reply(database_url: str) -> None:
    agent = SupportAgent(
        database_url, ScriptedChatModel(["Hello, how can I help?"]), FakeCommercePort()
    )

    turn = await agent.open_case("Where is my order?", correlation_id=uuid4())

    assert turn.reply.role == "agent"
    assert turn.reply.content == "Hello, how can I help?"


async def test_a_turn_stores_both_messages_with_its_correlation_id(database_url: str) -> None:
    agent = SupportAgent(
        database_url, ScriptedChatModel(["Hello, how can I help?"]), FakeCommercePort()
    )
    correlation_id = uuid4()

    turn = await agent.open_case("Where is my order?", correlation_id=correlation_id)

    stored = await agent.messages(turn.case_id)
    assert [(m.role, m.content, m.correlation_id) for m in stored] == [
        ("shopper", "Where is my order?", correlation_id),
        ("agent", "Hello, how can I help?", correlation_id),
    ]
    assert stored[-1] == turn.reply


async def test_the_case_is_open_again_after_the_reply(database_url: str) -> None:
    agent = SupportAgent(
        database_url, ScriptedChatModel(["First reply", "Second reply"]), FakeCommercePort()
    )
    first = await agent.open_case("Hi", correlation_id=uuid4())

    second = await agent.take_turn(first.case_id, "Anyone there?", correlation_id=uuid4())

    assert second.reply.content == "Second reply"
    assert (await agent.case(first.case_id)).status == "open"


async def test_the_history_comes_only_from_the_database(database_url: str) -> None:
    first = await SupportAgent(
        database_url, ScriptedChatModel(["Original reply"]), FakeCommercePort()
    ).open_case("Where is my order?", correlation_id=uuid4())
    # Change the stored reply behind the agent's back. The next turn, on a new
    # agent with a new model, must show the model what the database says.
    async with await psycopg.AsyncConnection.connect(database_url) as conn:
        await conn.execute(
            "UPDATE messages SET content = 'Stored reply' WHERE id = %s", (first.reply.id,)
        )
    model = ScriptedChatModel(["Second reply"], record=True)

    await SupportAgent(database_url, model, FakeCommercePort()).take_turn(
        first.case_id, "Order 1001", correlation_id=uuid4()
    )

    [seen] = model.calls
    assert isinstance(seen[0], SystemMessage)
    assert [(type(m), m.text) for m in seen[1:]] == [
        (HumanMessage, "Where is my order?"),
        (AIMessage, "Stored reply"),
        (HumanMessage, "Order 1001"),
    ]


async def test_a_turn_on_an_unknown_case_is_refused(database_url: str) -> None:
    agent = SupportAgent(database_url, ScriptedChatModel(["Never sent"]), FakeCommercePort())

    with pytest.raises(CaseNotFoundError):
        await agent.take_turn(uuid4(), "Hello?", correlation_id=uuid4())


async def test_a_turn_that_fails_keeps_the_message_and_hands_the_case_off(
    database_url: str,
) -> None:
    agent = SupportAgent(database_url, ScriptedChatModel(["Only reply"]), FakeCommercePort())
    first = await agent.open_case("Hi", correlation_id=uuid4())

    turn = await agent.take_turn(first.case_id, "Still there?", correlation_id=uuid4())

    assert turn.case_id == first.case_id
    assert turn.reply.content == AGENT_FAILURE_REPLY
    assert (await agent.case(first.case_id)).status == "handed_off"
    assert [m.content for m in await agent.messages(first.case_id)][-2:] == [
        "Still there?",
        AGENT_FAILURE_REPLY,
    ]


async def test_a_retry_answers_a_message_left_unanswered_without_storing_it_again(
    database_url: str,
) -> None:
    agent = SupportAgent(database_url, ScriptedChatModel(["First reply"]), FakeCommercePort())
    first = await agent.open_case("Hi", correlation_id=uuid4())
    # The turn was cut short after the message was stored, such as by a crash.
    async with await psycopg.AsyncConnection.connect(database_url) as conn:
        await conn.execute(
            "INSERT INTO messages (id, case_id, role, content, correlation_id, actor)"
            " VALUES (%s, %s, 'shopper', 'Order 1001', %s, 'shopper')",
            (uuid4(), first.case_id, uuid4()),
        )
    model = ScriptedChatModel(["Your order has shipped."], record=True)

    retried = await SupportAgent(database_url, model, FakeCommercePort()).take_turn(
        first.case_id, "Order 1001", correlation_id=uuid4(), retry=True
    )

    assert retried.reply.content == "Your order has shipped."
    assert [(m.role, m.content) for m in await agent.messages(first.case_id)] == [
        ("shopper", "Hi"),
        ("agent", "First reply"),
        ("shopper", "Order 1001"),
        ("agent", "Your order has shipped."),
    ]
    [seen] = model.calls
    assert [m.text for m in seen[1:]] == ["Hi", "First reply", "Order 1001"]


async def test_a_retry_of_an_answered_message_returns_the_stored_reply(database_url: str) -> None:
    # The reply was stored, but the shopper never saw it, so they retry.
    agent = SupportAgent(
        database_url, ScriptedChatModel(["First reply", "Second reply"]), FakeCommercePort()
    )
    first = await agent.open_case("Hi", correlation_id=uuid4())
    answered = await agent.take_turn(first.case_id, "Order 1001", correlation_id=uuid4())

    retried = await agent.take_turn(first.case_id, "Order 1001", correlation_id=uuid4(), retry=True)

    assert retried.reply == answered.reply
    assert [m.content for m in await agent.messages(first.case_id)] == [
        "Hi",
        "First reply",
        "Order 1001",
        "Second reply",
    ]
    assert (await agent.case(first.case_id)).status == "open"


async def test_a_retry_of_a_message_that_never_arrived_stores_it_once(database_url: str) -> None:
    agent = SupportAgent(
        database_url, ScriptedChatModel(["First reply", "Second reply"]), FakeCommercePort()
    )
    first = await agent.open_case("Hi", correlation_id=uuid4())

    retried = await agent.take_turn(first.case_id, "Order 1001", correlation_id=uuid4(), retry=True)

    assert retried.reply.content == "Second reply"
    assert [m.content for m in await agent.messages(first.case_id)] == [
        "Hi",
        "First reply",
        "Order 1001",
        "Second reply",
    ]


async def test_a_first_message_that_fails_still_leaves_its_case_handed_off(
    database_url: str,
) -> None:
    agent = SupportAgent(database_url, ScriptedChatModel([]), FakeCommercePort())

    turn = await agent.open_case("Hi", correlation_id=uuid4())

    assert (await agent.case(turn.case_id)).status == "handed_off"
    assert [m.content for m in await agent.messages(turn.case_id)] == ["Hi", AGENT_FAILURE_REPLY]
