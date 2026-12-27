"""Handoff and the support case's states, through one turn of the core.

The model is scripted and the port is a fake one, so these run the real loop,
the real tool wrapper and the real records with no model and no store.
"""

import asyncio
import json
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from langchain_core.messages import BaseMessage, ToolMessage

from agent_core import (
    AGENT_FAILURE_REPLY,
    HANDOFF_PRIORITY,
    HANDOFF_REPLY,
    CaseClosedError,
    CaseNotOpenError,
    FakeCommercePort,
    ScriptedChatModel,
    SupportAgent,
    tool_call,
)
from agent_core.handoff import VERIFICATION_LOCKED_REPLY


def agent(
    database_url: str, model: ScriptedChatModel, port: FakeCommercePort | None = None
) -> SupportAgent:
    return SupportAgent(database_url, model, port or FakeCommercePort(), read_retry_delay_seconds=0)


def tool_results(calls: list[list[BaseMessage]]) -> list[dict[str, Any]]:
    """Every tool result the model was given, parsed, in order and without repeats."""
    seen: dict[str, dict[str, Any]] = {}
    for call in calls:
        for message in call:
            if isinstance(message, ToolMessage):
                seen[message.tool_call_id] = json.loads(message.text)
    return list(seen.values())


async def make_idle(database_url: str, case_id: UUID, hours: float) -> None:
    """Moves the case's last activity into the past, as if that long had passed."""
    async with await psycopg.AsyncConnection.connect(database_url) as conn:
        await conn.execute(
            "UPDATE support_cases SET last_activity_at = now() - make_interval(secs => %s)"
            " WHERE id = %s",
            (hours * 3600, case_id),
        )


@pytest.mark.parametrize(
    ("reason", "priority"),
    [
        ("complaint", "P2"),
        ("order_problem", "P3"),
        ("wants_human", "P3"),
        ("policy_question", "P4"),
        ("out_of_scope", "P4"),
    ],
)
async def test_the_model_hands_off_with_a_reason_and_the_code_sets_its_priority(
    database_url: str, reason: str, priority: str
) -> None:
    model = ScriptedChatModel([tool_call("hand_off_to_human", reason=reason), "Never said."])
    support = agent(database_url, model)

    turn = await support.open_case("I want to talk to someone", correlation_id=uuid4())

    case = await support.case(turn.case_id)
    assert (case.status, case.handoff_reason, case.handoff_priority) == (
        "handed_off",
        reason,
        priority,
    )
    assert turn.status == "handed_off"
    assert turn.reply.content == HANDOFF_REPLY
    [execution] = await support.tool_executions(turn.case_id)
    assert (execution.tool, execution.status) == ("hand_off_to_human", "succeeded")


def test_every_reason_has_the_priority_of_the_design_table() -> None:
    # The code-set reasons too: `budget_exceeded` is raised by the budgets ticket.
    assert HANDOFF_PRIORITY == {
        "complaint": "P2",
        "order_problem": "P3",
        "wants_human": "P3",
        "policy_question": "P4",
        "out_of_scope": "P4",
        "verification_locked": "P1",
        "budget_exceeded": "P3",
        "agent_failure": "P3",
    }


def test_the_fixed_handoff_reply_says_a_person_replies_by_email_within_1_business_day() -> None:
    assert "a person will reply by email within 1 business day" in HANDOFF_REPLY.lower()


async def test_a_complaint_is_p2_and_flags_the_case_as_a_complaint(database_url: str) -> None:
    model = ScriptedChatModel([tool_call("hand_off_to_human", reason="complaint")])
    support = agent(database_url, model)

    turn = await support.open_case("This is outrageous", correlation_id=uuid4())

    case = await support.case(turn.case_id)
    assert (case.handoff_priority, case.complaint) == ("P2", True)


async def test_any_other_handoff_leaves_the_complaint_flag_unset(database_url: str) -> None:
    model = ScriptedChatModel([tool_call("hand_off_to_human", reason="wants_human")])
    support = agent(database_url, model)

    turn = await support.open_case("A person, please", correlation_id=uuid4())

    assert (await support.case(turn.case_id)).complaint is False


@pytest.mark.parametrize(
    "reason",
    ["verification_locked", "budget_exceeded", "agent_failure", "urgent", "P1", ""],
)
async def test_the_tool_refuses_a_code_set_reason_or_any_other_value(
    database_url: str, reason: str
) -> None:
    model = ScriptedChatModel(
        [tool_call("hand_off_to_human", reason=reason), "How else can I help?"], record=True
    )
    support = agent(database_url, model)

    turn = await support.open_case("Hello", correlation_id=uuid4())

    assert turn.reply.content == "How else can I help?"
    assert (await support.case(turn.case_id)).status == "open"
    [result] = tool_results(model.calls)
    assert result["data"]["error"] == "invalid_arguments"
    [execution] = await support.tool_executions(turn.case_id)
    assert execution.status == "failed"


async def test_no_tool_argument_sets_the_priority(database_url: str) -> None:
    model = ScriptedChatModel(
        [
            tool_call("hand_off_to_human", reason="out_of_scope", priority="P1"),
            "How else can I help?",
        ]
    )
    support = agent(database_url, model)

    turn = await support.open_case("Cancel my order", correlation_id=uuid4())

    case = await support.case(turn.case_id)
    assert (case.status, case.handoff_priority) == ("open", None)


async def test_a_handoff_writes_nothing_to_the_store(database_url: str) -> None:
    port = FakeCommercePort()
    model = ScriptedChatModel([tool_call("hand_off_to_human", reason="order_problem")])

    await agent(database_url, model, port).open_case("My ring is broken", correlation_id=uuid4())

    assert port.verifications == []
    assert port.order_calls == []


async def test_a_handoff_ends_the_turn_without_another_model_call(database_url: str) -> None:
    model = ScriptedChatModel([tool_call("hand_off_to_human", reason="wants_human")], record=True)

    await agent(database_url, model).open_case("A person, please", correlation_id=uuid4())

    assert len(model.calls) == 1


async def test_the_talk_to_a_person_button_hands_off_as_wants_human_without_a_model_call(
    database_url: str,
) -> None:
    model = ScriptedChatModel(["How can I help?"], record=True)
    support = agent(database_url, model)
    first = await support.open_case("Hi", correlation_id=uuid4())

    turn = await support.hand_off(first.case_id, correlation_id=uuid4())

    assert len(model.calls) == 1  # The first message's turn only.
    assert turn.reply.content == HANDOFF_REPLY
    assert turn.status == "handed_off"
    case = await support.case(first.case_id)
    assert (case.status, case.handoff_reason, case.handoff_priority) == (
        "handed_off",
        "wants_human",
        "P3",
    )
    assert [m.content for m in await support.messages(first.case_id)][-1] == HANDOFF_REPLY


async def test_the_button_on_a_case_already_handed_off_changes_nothing(database_url: str) -> None:
    model = ScriptedChatModel([tool_call("hand_off_to_human", reason="complaint")])
    support = agent(database_url, model)
    first = await support.open_case("This is outrageous", correlation_id=uuid4())

    turn = await support.hand_off(first.case_id, correlation_id=uuid4())

    assert turn.reply.content == HANDOFF_REPLY
    case = await support.case(first.case_id)
    assert (case.handoff_reason, case.handoff_priority) == ("complaint", "P2")
    assert len(await support.messages(first.case_id)) == 2


async def test_the_button_is_refused_while_the_agent_is_answering(database_url: str) -> None:
    support = agent(database_url, ScriptedChatModel(["Hi", "Here you are."], delay_seconds=0.5))
    first = await support.open_case("Hi", correlation_id=uuid4())
    running = asyncio.create_task(
        support.take_turn(first.case_id, "Order 1042", correlation_id=uuid4())
    )
    async with asyncio.timeout(5):
        while (await support.case(first.case_id)).status != "agent_working":
            await asyncio.sleep(0.01)

    with pytest.raises(CaseNotOpenError):
        await support.hand_off(first.case_id, correlation_id=uuid4())

    assert (await running).status == "open"


async def test_a_locked_verification_hands_off_as_verification_locked_at_p1(
    database_url: str,
) -> None:
    port = FakeCommercePort()
    wrong = {"email": "anna@example.test", "order_number": "1042", "postcode": "11-111"}
    model = ScriptedChatModel([tool_call("verify_shopper", **wrong)], repeat=True)
    support = agent(database_url, model, port)
    case_id = (await support.open_case("Order 1042", correlation_id=uuid4())).case_id
    for _ in range(4):
        await support.take_turn(case_id, "Try again", correlation_id=uuid4())

    locked = await support.take_turn(case_id, "Once more", correlation_id=uuid4())

    assert locked.reply.content == VERIFICATION_LOCKED_REPLY
    case = await support.case(case_id)
    assert (case.status, case.handoff_reason, case.handoff_priority) == (
        "handed_off",
        "verification_locked",
        "P1",
    )
    outcomes = [v.outcome for v in await support.verifications(case_id)]
    assert outcomes == ["failed"] * 5 + ["locked"]


def test_the_lockout_reply_says_verification_is_locked_and_a_person_will_reply() -> None:
    reply = VERIFICATION_LOCKED_REPLY.lower()

    assert "verification is locked" in reply
    assert "a person will reply by email within 1 business day" in reply


async def test_a_request_unrelated_to_the_store_gets_a_refusal_and_no_handoff(
    database_url: str,
) -> None:
    model = ScriptedChatModel(["Sorry, I can only help with store matters."])
    support = agent(database_url, model)

    turn = await support.open_case("Write me a poem about the sea", correlation_id=uuid4())

    assert turn.status == "open"
    case = await support.case(turn.case_id)
    assert (case.status, case.handoff_reason) == ("open", None)
    assert await support.tool_executions(turn.case_id) == []


async def test_a_case_that_fails_ends_handed_off_with_an_apology(database_url: str) -> None:
    # The script runs out: the model fails the turn.
    support = agent(database_url, ScriptedChatModel([]))

    turn = await support.open_case("Hi", correlation_id=uuid4())

    assert turn.reply.content == AGENT_FAILURE_REPLY
    case = await support.case(turn.case_id)
    assert (case.status, case.handoff_reason, case.handoff_priority) == (
        "handed_off",
        "agent_failure",
        "P3",
    )


async def test_a_second_schema_failure_ends_the_case_handed_off(database_url: str) -> None:
    model = ScriptedChatModel(
        [tool_call("hand_off_to_human", reason="urgent"), tool_call("no_such_tool"), "Never."]
    )
    support = agent(database_url, model)

    turn = await support.open_case("Hi", correlation_id=uuid4())

    case = await support.case(turn.case_id)
    assert (case.status, case.handoff_reason) == ("handed_off", "agent_failure")


async def test_a_message_after_a_handoff_opens_a_new_case(database_url: str) -> None:
    model = ScriptedChatModel(
        [tool_call("hand_off_to_human", reason="wants_human"), "Hello again."], record=True
    )
    support = agent(database_url, model)
    first = await support.open_case("A person, please", correlation_id=uuid4())

    turn = await support.take_turn(first.case_id, "One more thing", correlation_id=uuid4())

    assert turn.case_id != first.case_id
    assert turn.reply.content == "Hello again."
    assert [m.content for m in await support.messages(turn.case_id)] == [
        "One more thing",
        "Hello again.",
    ]
    assert (await support.case(first.case_id)).status == "handed_off"
    # The new case's history holds only its own messages.
    assert [m.text for m in model.calls[-1][1:]] == ["One more thing"]


async def test_a_message_after_a_handoff_can_be_refused_instead_of_opening_a_case(
    database_url: str,
) -> None:
    model = ScriptedChatModel([tool_call("hand_off_to_human", reason="wants_human")])
    support = agent(database_url, model)
    first = await support.open_case("A person, please", correlation_id=uuid4())

    with pytest.raises(CaseClosedError) as closed:
        await support.take_turn(
            first.case_id, "One more thing", correlation_id=uuid4(), open_new_case=False
        )

    assert closed.value.status == "handed_off"
    assert len(await support.messages(first.case_id)) == 2


async def test_a_case_idle_for_24_hours_is_resolved_and_the_message_opens_a_new_case(
    database_url: str,
) -> None:
    support = agent(database_url, ScriptedChatModel(["First reply", "New case reply"]))
    first = await support.open_case("Hi", correlation_id=uuid4())
    await make_idle(database_url, first.case_id, hours=24.01)

    turn = await support.take_turn(first.case_id, "Back again", correlation_id=uuid4())

    assert turn.case_id != first.case_id
    assert turn.reply.content == "New case reply"
    resolved = await support.case(first.case_id)
    assert (resolved.status, resolved.handoff_reason) == ("resolved", None)
    assert [m.content for m in await support.messages(first.case_id)] == ["Hi", "First reply"]


async def test_a_case_idle_for_less_than_24_hours_takes_the_message(database_url: str) -> None:
    support = agent(database_url, ScriptedChatModel(["First reply", "Second reply"]))
    first = await support.open_case("Hi", correlation_id=uuid4())
    await make_idle(database_url, first.case_id, hours=23.9)

    turn = await support.take_turn(first.case_id, "Back again", correlation_id=uuid4())

    assert turn.case_id == first.case_id
    assert (await support.case(first.case_id)).status == "open"


async def test_a_message_after_a_resolved_case_opens_a_new_case(database_url: str) -> None:
    support = agent(database_url, ScriptedChatModel(["First", "Second", "Third"]))
    first = await support.open_case("Hi", correlation_id=uuid4())
    await make_idle(database_url, first.case_id, hours=25)
    second = await support.take_turn(first.case_id, "Back", correlation_id=uuid4())

    third = await support.take_turn(first.case_id, "Again", correlation_id=uuid4())

    assert len({first.case_id, second.case_id, third.case_id}) == 3


async def test_a_retry_after_a_handoff_returns_the_handoff_reply(database_url: str) -> None:
    # The handoff was stored, but the shopper never saw it, so they retry.
    model = ScriptedChatModel([tool_call("hand_off_to_human", reason="wants_human")])
    support = agent(database_url, model)
    first = await support.open_case("A person, please", correlation_id=uuid4())

    retried = await support.take_turn(
        first.case_id, "A person, please", correlation_id=uuid4(), retry=True
    )

    assert retried.case_id == first.case_id
    assert retried.reply.content == HANDOFF_REPLY
    assert len(await support.messages(first.case_id)) == 2


async def test_handed_off_cases_are_listed_with_their_reason_and_priority(
    database_url: str,
) -> None:
    support = agent(
        database_url,
        ScriptedChatModel(
            [
                tool_call("hand_off_to_human", reason="policy_question"),
                tool_call("hand_off_to_human", reason="complaint"),
                "Still open.",
            ]
        ),
    )
    policy = await support.open_case("What is your returns policy?", correlation_id=uuid4())
    complaint = await support.open_case("This is outrageous", correlation_id=uuid4())
    await support.open_case("Hello", correlation_id=uuid4())

    listed = await support.handed_off_cases()

    assert [(c.id, c.reason, c.priority, c.complaint) for c in listed] == [
        (complaint.case_id, "complaint", "P2", True),
        (policy.case_id, "policy_question", "P4", False),
    ]
