"""Traces of turns: one per turn, under its correlation ID, and masked.

The export to Langfuse is replaced by an in-memory one, the system boundary,
so these check exactly what would leave the stack.
"""

import json
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from langchain_core.messages import BaseMessage
from langchain_core.outputs import ChatResult
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from agent_core import (
    Budgets,
    FakeCommercePort,
    FakeOrder,
    LangfuseTracing,
    ScriptedChatModel,
    SupportAgent,
    tool_call,
)
from agent_core.port import Order, OrderItem, Tracking

ANNA = FakeOrder(
    order=Order(
        order_number="1042",
        placed_at=datetime(2026, 11, 1, 10, tzinfo=UTC),
        status="shipped",
        after_sale="none",
        items=[OrderItem(title="Silver ring", variant="Size 14", sku="RING-14", quantity=1)],
        shipping_method="InPost courier",
        tracking=[Tracking(number="TRACK-1042")],
    ),
    email="anna@example.test",
    postcode="00-950",
)

EMAIL = "Anna@Example.test"
MESSAGE = (
    f"Hi, my name is Anna Kowalska. Where is my order 1042? {EMAIL}, 00950. "
    "I live at ul. Marszałkowska 10/12, call me on +48 600 700 800."
)
REPLY = (
    "Thanks Anna Kowalska. Your order 1042 has shipped with InPost courier, "
    "tracking TRACK-1042. We'll ship to ul. Marszałkowska 10/12."
)
PERSONAL_DATA = [
    "Anna",
    "Kowalska",
    EMAIL,
    EMAIL.lower(),
    "00950",
    "00-950",
    "Marszałkowska",
    "600 700 800",
]


@pytest.fixture
def exporter() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def tracing(exporter: InMemorySpanExporter) -> Iterator[LangfuseTracing]:
    traced = LangfuseTracing(
        f"pk-lf-test-{uuid4().hex}",
        "sk-lf-test-0123456789abcdef",
        # Nothing listens on port 1: the exporter above replaces the network.
        base_url="http://127.0.0.1:1",
        span_exporter=exporter,
    )
    yield traced
    traced.shutdown()


def order_status_agent(
    database_url: str, tracing: LangfuseTracing, port: FakeCommercePort | None = None
) -> SupportAgent:
    model = ScriptedChatModel(
        [
            tool_call("verify_shopper", email=EMAIL, order_number="1042", postcode="00950"),
            tool_call("get_order", order_number="1042"),
            REPLY,
        ]
    )
    port = port or FakeCommercePort(orders=[ANNA])
    return SupportAgent(database_url, model, port, tracing=tracing, read_retry_delay_seconds=0)


def exported(tracing: LangfuseTracing, exporter: InMemorySpanExporter) -> list[ReadableSpan]:
    tracing.flush()
    return list(exporter.get_finished_spans())


def roots(spans: list[ReadableSpan]) -> list[ReadableSpan]:
    """The spans whose parent was not exported: the top of each trace."""
    exported_ids = {span.context.span_id for span in spans if span.context is not None}
    return [
        span for span in spans if span.parent is None or span.parent.span_id not in exported_ids
    ]


def trace_id(span: ReadableSpan) -> str:
    assert span.context is not None
    return format(span.context.trace_id, "032x")


def observation_type(span: ReadableSpan) -> str:
    return str((span.attributes or {}).get("langfuse.observation.type"))


def everything_sent(spans: list[ReadableSpan]) -> str:
    return json.dumps(
        [
            {
                "name": span.name,
                "attributes": dict(span.attributes or {}),
                "status": span.status.description,
                "events": [
                    {"name": event.name, "attributes": dict(event.attributes or {})}
                    for event in span.events
                ],
            }
            for span in spans
        ],
        ensure_ascii=False,
    )


class FailingChatModel(ScriptedChatModel):
    """A model whose provider refuses the call, quoting the request back."""

    def _generate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> ChatResult:
        raise RuntimeError(f"the provider refused the request: {messages[-1].text}")


async def test_a_turn_is_one_trace_under_its_correlation_id(
    database_url: str, tracing: LangfuseTracing, exporter: InMemorySpanExporter
) -> None:
    correlation_id = uuid4()

    await order_status_agent(database_url, tracing).open_case(MESSAGE, correlation_id)

    spans = exported(tracing, exporter)
    assert {trace_id(span) for span in spans} == {correlation_id.hex}
    assert [span.name for span in roots(spans)] == ["turn"]


async def test_the_trace_holds_the_turns_model_calls_and_tool_calls(
    database_url: str, tracing: LangfuseTracing, exporter: InMemorySpanExporter
) -> None:
    await order_status_agent(database_url, tracing).open_case(MESSAGE, uuid4())

    spans = exported(tracing, exporter)
    generations = [span for span in spans if observation_type(span) == "generation"]
    tools = [span.name for span in spans if observation_type(span) == "tool"]
    assert len(generations) == 3
    assert tools == ["verify_shopper", "get_order"]


async def test_the_trace_keeps_the_names_of_the_tools_the_model_called(
    database_url: str, tracing: LangfuseTracing, exporter: InMemorySpanExporter
) -> None:
    await order_status_agent(database_url, tracing).open_case(MESSAGE, uuid4())

    spans = exported(tracing, exporter)
    outputs = [
        json.loads(str((span.attributes or {})["langfuse.observation.output"]))
        for span in spans
        if observation_type(span) == "generation"
    ]
    called = [call["name"] for output in outputs for call in output.get("tool_calls", [])]
    assert called == ["verify_shopper", "get_order"]


async def test_the_trace_carries_the_correlation_id_of_the_turns_rows(
    database_url: str, tracing: LangfuseTracing, exporter: InMemorySpanExporter
) -> None:
    agent = order_status_agent(database_url, tracing)

    turn = await agent.open_case(MESSAGE, uuid4())

    rows = {execution.correlation_id for execution in await agent.tool_executions(turn.case_id)}
    rows |= {
        verification.correlation_id for verification in await agent.verifications(turn.case_id)
    }
    rows |= {message.correlation_id for message in await agent.messages(turn.case_id)}
    [root] = roots(exported(tracing, exporter))
    attributes = root.attributes or {}
    assert len(rows) == 1
    assert {UUID(trace_id(root))} == rows
    assert json.loads(str(attributes["langfuse.observation.metadata.correlation_id"])) == str(
        rows.pop()
    )
    assert attributes["session.id"] == str(turn.case_id)


async def test_no_personal_data_leaves_in_the_message_arguments_results_or_reply(
    database_url: str, tracing: LangfuseTracing, exporter: InMemorySpanExporter
) -> None:
    await order_status_agent(database_url, tracing).open_case(MESSAGE, uuid4())

    sent = everything_sent(exported(tracing, exporter))
    for value in PERSONAL_DATA:
        assert value not in sent
    # What the trace is followed by stays.
    assert "1042" in sent
    assert "TRACK-1042" in sent


async def test_personal_data_in_a_tool_result_is_masked(
    database_url: str, tracing: LangfuseTracing, exporter: InMemorySpanExporter
) -> None:
    # The port carries no personal data, but a store's free text could.
    noted = ANNA.order.model_copy(
        update={"shipping_method": "Courier, the driver calls +48 600 700 800"}
    )
    port = FakeCommercePort(orders=[replace(ANNA, order=noted)])

    await order_status_agent(database_url, tracing, port).open_case("Where is it?", uuid4())

    sent = everything_sent(exported(tracing, exporter))
    assert "the driver calls [phone]" in sent
    assert "600 700 800" not in sent


async def test_no_verification_grant_leaves(
    database_url: str, tracing: LangfuseTracing, exporter: InMemorySpanExporter
) -> None:
    port = FakeCommercePort(orders=[ANNA])

    await order_status_agent(database_url, tracing, port).open_case(MESSAGE, uuid4())

    grants = list(port.grants)
    sent = everything_sent(exported(tracing, exporter))
    assert len(grants) == 1
    assert grants[0] not in sent


async def test_a_failed_turn_is_traced_without_its_error_message(
    database_url: str, tracing: LangfuseTracing, exporter: InMemorySpanExporter
) -> None:
    model = ScriptedChatModel([])  # no reply at all: the model fails
    agent = SupportAgent(database_url, model, FakeCommercePort(orders=[]), tracing=tracing)

    turn = await agent.open_case(MESSAGE, uuid4())

    assert turn.status == "handed_off"

    spans = exported(tracing, exporter)
    [root] = roots(spans)
    assert (root.attributes or {})["langfuse.observation.level"] == "ERROR"
    assert not root.events
    assert "Kowalska" not in everything_sent(spans)


async def test_a_failed_model_call_is_traced_without_its_error_message(
    database_url: str, tracing: LangfuseTracing, exporter: InMemorySpanExporter
) -> None:
    agent = SupportAgent(
        database_url,
        FailingChatModel(replies=[]),
        FakeCommercePort(orders=[]),
        tracing=tracing,
        # Each retry fails the same way, and sooner.
        budgets=Budgets(model_retry_delay_seconds=0),
    )

    turn = await agent.open_case(MESSAGE, uuid4())

    assert turn.status == "handed_off"

    spans = exported(tracing, exporter)
    sent = everything_sent(spans)
    assert {span.status.description for span in spans if span.status.description} == {
        "RuntimeError"
    }
    for value in PERSONAL_DATA:
        assert value not in sent


async def test_without_tracing_a_turn_runs_the_same(database_url: str) -> None:
    model = ScriptedChatModel(["Hello."])
    agent = SupportAgent(database_url, model, FakeCommercePort(orders=[]))

    turn = await agent.open_case(MESSAGE, uuid4())

    assert turn.reply.content == "Hello."
