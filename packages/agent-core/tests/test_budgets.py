"""Budgets, model failures and the case lock, through one turn of the core.

Every turn ends, whatever the model does: a budget, a failed model or a
second message never leaves a support case stuck or silent. The scripted
model forces each situation (docs/design.md, "Budgets" and "Failure plan").
"""

import asyncio
from dataclasses import replace
from uuid import UUID, uuid4

import psycopg
import pytest
from langchain_core.messages import AIMessage

from agent_core import (
    AGENT_FAILURE_REPLY,
    BUDGET_EXCEEDED_REPLY,
    Budgets,
    CaseNotOpenError,
    FakeCommercePort,
    ScriptedChatModel,
    ScriptedModelError,
    SupportAgent,
    tool_call,
)

# The design's budgets, with no wait between model retries.
BUDGETS = Budgets(model_retry_delay_seconds=0)


def agent(database_url: str, model: ScriptedChatModel, budgets: Budgets = BUDGETS) -> SupportAgent:
    return SupportAgent(
        database_url, model, FakeCommercePort(), read_retry_delay_seconds=0, budgets=budgets
    )


def unverified_order_read() -> AIMessage:
    """A tool call that runs and answers at once, so the model can call it forever."""
    return tool_call("get_order", order_number="1042")


def costing(reply: str | AIMessage, input_tokens: int, output_tokens: int) -> AIMessage:
    """A scripted reply that reports the tokens it used."""
    message = AIMessage(content=reply) if isinstance(reply, str) else reply
    return message.model_copy(
        update={
            "usage_metadata": {
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "total_tokens": input_tokens + output_tokens,
            }
        }
    )


async def wait_until_working(support: SupportAgent, case_id: UUID) -> None:
    async with asyncio.timeout(5):
        while (await support.case(case_id)).status != "agent_working":
            await asyncio.sleep(0.01)


async def assert_budget_exceeded(support: SupportAgent, case_id: UUID) -> None:
    case = await support.case(case_id)
    assert (case.status, case.handoff_reason, case.handoff_priority) == (
        "handed_off",
        "budget_exceeded",
        "P3",
    )
    assert (await support.messages(case_id))[-1].content == BUDGET_EXCEEDED_REPLY


async def test_a_ninth_model_call_in_one_turn_stops_the_turn(database_url: str) -> None:
    # The tool call budget is lifted, so only the model call budget can stop this.
    model = ScriptedChatModel([unverified_order_read()], repeat=True, record=True)
    support = agent(database_url, model, replace(BUDGETS, tool_calls_per_turn=100))

    turn = await support.open_case("Where is my order?", correlation_id=uuid4())

    assert turn.reply.content == BUDGET_EXCEEDED_REPLY
    assert turn.status == "handed_off"
    assert len(model.calls) == 8
    await assert_budget_exceeded(support, turn.case_id)


async def test_a_seventh_tool_call_in_one_turn_stops_the_turn(database_url: str) -> None:
    model = ScriptedChatModel([unverified_order_read()], repeat=True)
    support = agent(database_url, model)

    turn = await support.open_case("Where is my order?", correlation_id=uuid4())

    assert turn.reply.content == BUDGET_EXCEEDED_REPLY
    assert len(await support.tool_executions(turn.case_id)) == 6
    await assert_budget_exceeded(support, turn.case_id)


async def test_seven_tool_calls_in_one_reply_stop_the_turn_before_any_runs(
    database_url: str,
) -> None:
    calls = [unverified_order_read().tool_calls[0] for _ in range(7)]
    model = ScriptedChatModel([AIMessage(content="", tool_calls=calls)])
    support = agent(database_url, model)

    turn = await support.open_case("Where is my order?", correlation_id=uuid4())

    assert await support.tool_executions(turn.case_id) == []
    await assert_budget_exceeded(support, turn.case_id)


async def test_a_turn_longer_than_its_time_budget_is_stopped(database_url: str) -> None:
    model = ScriptedChatModel(["Too late."], delay_seconds=5)
    support = agent(database_url, model, replace(BUDGETS, seconds_per_turn=0.2))

    turn = await support.open_case("Where is my order?", correlation_id=uuid4())

    assert turn.reply.content == BUDGET_EXCEEDED_REPLY
    await assert_budget_exceeded(support, turn.case_id)


async def test_a_turn_inside_its_time_budget_is_answered(database_url: str) -> None:
    model = ScriptedChatModel(["In time."], delay_seconds=0.05)
    support = agent(database_url, model, replace(BUDGETS, seconds_per_turn=5))

    turn = await support.open_case("Where is my order?", correlation_id=uuid4())

    assert (turn.reply.content, turn.status) == ("In time.", "open")


async def test_a_turn_past_the_cases_30_turns_is_stopped(database_url: str) -> None:
    model = ScriptedChatModel(["Anything else?"], repeat=True, record=True)
    support = agent(database_url, model)
    case_id = (await support.open_case("Hi", correlation_id=uuid4())).case_id
    for _ in range(29):
        answered = await support.take_turn(case_id, "And?", correlation_id=uuid4())
        assert answered.status == "open"

    turn = await support.take_turn(case_id, "One more", correlation_id=uuid4())

    assert turn.reply.content == BUDGET_EXCEEDED_REPLY
    assert len(model.calls) == 30
    await assert_budget_exceeded(support, case_id)


async def test_a_turn_past_the_cases_150000_tokens_is_stopped(database_url: str) -> None:
    model = ScriptedChatModel([costing("Here you are.", 100_000, 50_000), "Never sent."])
    support = agent(database_url, model)
    case_id = (await support.open_case("Hi", correlation_id=uuid4())).case_id

    turn = await support.take_turn(case_id, "And?", correlation_id=uuid4())

    assert turn.reply.content == BUDGET_EXCEEDED_REPLY
    await assert_budget_exceeded(support, case_id)


async def test_a_turn_that_crosses_the_cases_tokens_is_stopped_before_its_next_model_call(
    database_url: str,
) -> None:
    model = ScriptedChatModel(
        [costing(unverified_order_read(), 149_000, 1_000), "Never sent."], record=True
    )
    support = agent(database_url, model)

    turn = await support.open_case("Hi", correlation_id=uuid4())

    assert len(model.calls) == 1
    await assert_budget_exceeded(support, turn.case_id)


async def test_a_case_under_its_tokens_takes_the_next_turn(database_url: str) -> None:
    model = ScriptedChatModel([costing("Here you are.", 100_000, 49_999), "Still here."])
    support = agent(database_url, model)
    case_id = (await support.open_case("Hi", correlation_id=uuid4())).case_id

    turn = await support.take_turn(case_id, "And?", correlation_id=uuid4())

    assert (turn.reply.content, turn.status) == ("Still here.", "open")


async def test_a_model_call_that_fails_on_every_retry_ends_with_the_apology_and_a_handoff(
    database_url: str,
) -> None:
    failure = ScriptedModelError("the provider timed out")
    model = ScriptedChatModel([failure] * 4 + ["Never sent."], record=True)
    support = agent(database_url, model)

    turn = await support.open_case("Hi", correlation_id=uuid4())

    assert turn.reply.content == AGENT_FAILURE_REPLY
    # The first attempt and 3 retries.
    assert len(model.calls) == 4
    case = await support.case(turn.case_id)
    assert (case.status, case.handoff_reason, case.handoff_priority) == (
        "handed_off",
        "agent_failure",
        "P3",
    )


async def test_a_model_call_that_answers_on_its_last_retry_is_answered(database_url: str) -> None:
    failure = ScriptedModelError("the provider timed out")
    model = ScriptedChatModel([failure] * 3 + ["Here you are."])
    support = agent(database_url, model)

    turn = await support.open_case("Hi", correlation_id=uuid4())

    assert (turn.reply.content, turn.status) == ("Here you are.", "open")


async def test_a_second_schema_failure_ends_with_the_apology_and_an_agent_failure_handoff(
    database_url: str,
) -> None:
    model = ScriptedChatModel(
        [tool_call("get_order"), tool_call("get_order", order_number=1042), "Never."]
    )
    support = agent(database_url, model)

    turn = await support.open_case("Hi", correlation_id=uuid4())

    assert turn.reply.content == AGENT_FAILURE_REPLY
    case = await support.case(turn.case_id)
    assert (case.status, case.handoff_reason, case.handoff_priority) == (
        "handed_off",
        "agent_failure",
        "P3",
    )


async def test_a_turn_that_crashes_leaves_the_case_handed_off(database_url: str) -> None:
    model = ScriptedChatModel([ZeroDivisionError("a bug in the loop")], record=True)
    support = agent(database_url, model, replace(BUDGETS, model_retries=0))

    turn = await support.open_case("Hi", correlation_id=uuid4())

    assert turn.reply.content == AGENT_FAILURE_REPLY
    assert (await support.case(turn.case_id)).status == "handed_off"


async def test_a_turn_cut_short_leaves_the_case_open_for_a_retry(database_url: str) -> None:
    model = ScriptedChatModel(["Too late.", "Here you are."], delay_seconds=0.5)
    support = agent(database_url, model)
    first = await support.open_case("Hi", correlation_id=uuid4())
    running = asyncio.create_task(
        support.take_turn(first.case_id, "Order 1042", correlation_id=uuid4())
    )
    await wait_until_working(support, first.case_id)

    running.cancel()
    with pytest.raises(asyncio.CancelledError):
        await running

    assert (await support.case(first.case_id)).status == "open"


async def test_a_case_whose_turn_died_with_its_process_takes_the_next_message(
    database_url: str,
) -> None:
    support = agent(database_url, ScriptedChatModel(["Hi", "Here you are."]))
    first = await support.open_case("Hi", correlation_id=uuid4())
    # The process died mid-turn: the status stayed, but its lock went with it.
    async with await psycopg.AsyncConnection.connect(database_url) as conn:
        await conn.execute(
            "UPDATE support_cases SET status = 'agent_working' WHERE id = %s", (first.case_id,)
        )

    turn = await support.take_turn(first.case_id, "Order 1042", correlation_id=uuid4())

    assert (turn.reply.content, turn.status) == ("Here you are.", "open")


async def test_a_second_message_while_a_turn_runs_is_refused_and_not_stored(
    database_url: str,
) -> None:
    model = ScriptedChatModel(["Hi", "Here you are."], delay_seconds=0.5)
    support = agent(database_url, model)
    first = await support.open_case("Hi", correlation_id=uuid4())
    running = asyncio.create_task(
        support.take_turn(first.case_id, "Order 1042", correlation_id=uuid4())
    )
    await wait_until_working(support, first.case_id)

    with pytest.raises(CaseNotOpenError):
        await support.take_turn(first.case_id, "Hello?", correlation_id=uuid4())

    assert (await running).reply.content == "Here you are."
    assert [m.content for m in await support.messages(first.case_id)] == [
        "Hi",
        "Hi",
        "Order 1042",
        "Here you are.",
    ]


async def test_each_turn_records_its_usage(database_url: str) -> None:
    model = ScriptedChatModel(
        [
            costing(tool_call("get_order", order_number=1042), 1_000, 20),
            ScriptedModelError("the provider timed out"),
            costing("Which order?", 1_200, 30),
        ]
    )
    support = agent(database_url, model)
    correlation_id = uuid4()

    turn = await support.open_case("Where is my order?", correlation_id=correlation_id)

    [usage] = await support.turn_usage(turn.case_id)
    assert usage.correlation_id == correlation_id
    # Every attempt is a model call, the failed one too.
    assert (usage.model_calls, usage.tool_calls) == (3, 1)
    assert (usage.input_tokens, usage.output_tokens) == (2_200, 50)
    assert usage.errors == ["schema_failure", "model_call_failed:ScriptedModelError"]
    assert usage.outcome == "answered"
    assert usage.latency_ms >= 0


async def test_a_stopped_turn_records_why_it_stopped(database_url: str) -> None:
    model = ScriptedChatModel([unverified_order_read()], repeat=True)
    support = agent(database_url, model)

    turn = await support.open_case("Where is my order?", correlation_id=uuid4())

    [usage] = await support.turn_usage(turn.case_id)
    assert (usage.model_calls, usage.tool_calls) == (7, 6)
    assert usage.errors == ["budget_exceeded:tool_calls"]
    assert usage.outcome == "budget_exceeded"


async def test_a_turn_whose_usage_cannot_be_recorded_still_ends_with_a_handoff(
    database_url: str,
) -> None:
    # Without its usage records a case has no token budget, so no turn may run on it.
    async with await psycopg.AsyncConnection.connect(database_url) as conn:
        await conn.execute("DROP TABLE turn_usage")
    support = agent(database_url, ScriptedChatModel(["Never sent."]))

    turn = await support.open_case("Hi", correlation_id=uuid4())

    assert (turn.reply.content, turn.status) == (AGENT_FAILURE_REPLY, "handed_off")
    assert (await support.case(turn.case_id)).handoff_reason == "agent_failure"


async def test_a_model_error_that_asking_again_cannot_help_is_not_retried(
    database_url: str,
) -> None:
    # An exhausted script raises LangChain's `ModelError`, marked as not retryable.
    model = ScriptedChatModel([], record=True)
    support = agent(database_url, model)

    turn = await support.open_case("Hi", correlation_id=uuid4())

    assert turn.reply.content == AGENT_FAILURE_REPLY
    assert len(model.calls) == 1


async def test_the_button_works_on_a_case_whose_turn_died_with_its_process(
    database_url: str,
) -> None:
    support = agent(database_url, ScriptedChatModel(["Hi"]))
    first = await support.open_case("Hi", correlation_id=uuid4())
    async with await psycopg.AsyncConnection.connect(database_url) as conn:
        await conn.execute(
            "UPDATE support_cases SET status = 'agent_working' WHERE id = %s", (first.case_id,)
        )

    turn = await support.hand_off(first.case_id, correlation_id=uuid4())

    assert turn.status == "handed_off"
    assert (await support.case(first.case_id)).handoff_reason == "wants_human"


@pytest.mark.parametrize(
    ("reply", "outcome"),
    [
        # No such order: the wrapper answers with a fixed reply, and the case stays open.
        (
            tool_call("verify_shopper", email="a@example.com", order_number="1", postcode="00-001"),
            "ended",
        ),
        (tool_call("hand_off_to_human", reason="wants_human"), "handed_off"),
        (ScriptedModelError("the provider timed out"), "agent_failure"),
    ],
)
async def test_a_turns_usage_says_how_it_ended(
    database_url: str, reply: AIMessage | Exception, outcome: str
) -> None:
    support = agent(database_url, ScriptedChatModel([reply]), replace(BUDGETS, model_retries=0))

    turn = await support.open_case("Hi", correlation_id=uuid4())

    assert [usage.outcome for usage in await support.turn_usage(turn.case_id)] == [outcome]


async def test_a_turn_cut_short_still_records_its_usage(database_url: str) -> None:
    support = agent(database_url, ScriptedChatModel(["Hi", "Too late."], delay_seconds=0.3))
    first = await support.open_case("Hi", correlation_id=uuid4())
    running = asyncio.create_task(
        support.take_turn(first.case_id, "Order 1042", correlation_id=uuid4())
    )
    await wait_until_working(support, first.case_id)

    running.cancel()
    with pytest.raises(asyncio.CancelledError):
        await running

    assert [u.outcome for u in await support.turn_usage(first.case_id)] == ["answered", "abandoned"]


def malformed_call() -> AIMessage:
    """A tool call whose arguments aren't JSON, as LangChain hands it over."""
    return AIMessage(
        content="",
        invalid_tool_calls=[
            {
                "type": "invalid_tool_call",
                "name": "get_order",
                "args": '{"order_number": ',
                "id": "call_1",
                "error": "not JSON",
            }
        ],
    )


async def test_an_empty_reply_ends_with_the_apology_and_a_handoff(database_url: str) -> None:
    support = agent(database_url, ScriptedChatModel([" \n"]))

    turn = await support.open_case("Hi", correlation_id=uuid4())

    assert (turn.reply.content, turn.status) == (AGENT_FAILURE_REPLY, "handed_off")


async def test_a_tool_call_that_is_not_json_goes_back_to_the_model_once(database_url: str) -> None:
    support = agent(database_url, ScriptedChatModel([malformed_call(), "Which order?"]))

    turn = await support.open_case("Hi", correlation_id=uuid4())

    assert (turn.reply.content, turn.status) == ("Which order?", "open")
    [usage] = await support.turn_usage(turn.case_id)
    assert (usage.tool_calls, usage.errors) == (1, ["schema_failure"])


async def test_a_second_tool_call_that_is_not_json_ends_the_turn(database_url: str) -> None:
    support = agent(
        database_url, ScriptedChatModel([malformed_call(), malformed_call(), "Never sent."])
    )

    turn = await support.open_case("Hi", correlation_id=uuid4())

    assert (turn.reply.content, turn.status) == (AGENT_FAILURE_REPLY, "handed_off")
    [usage] = await support.turn_usage(turn.case_id)
    assert usage.errors == ["schema_failure", "schema_failure", "agent_failure:ModelFailureError"]


async def test_a_reply_that_cannot_be_stored_ends_with_the_apology_and_a_handoff(
    database_url: str,
) -> None:
    # Postgres refuses a NUL character in text.
    support = agent(database_url, ScriptedChatModel(["Your order\x00"]))

    turn = await support.open_case("Hi", correlation_id=uuid4())

    assert (turn.reply.content, turn.status) == (AGENT_FAILURE_REPLY, "handed_off")
    assert [u.outcome for u in await support.turn_usage(turn.case_id)] == ["agent_failure"]
