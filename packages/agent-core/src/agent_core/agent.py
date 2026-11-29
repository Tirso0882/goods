"""The entry point for one turn: a shopper message in, the agent's reply out.

The loop is LangChain's `create_agent` (ADR 0012). The chat model and the
commerce port are passed in, so tests can run a scripted model and a fake port.
Tracing is passed in too, and is off without it.
"""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from langchain.agents import create_agent
from langchain.agents.middleware import InputAgentState
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage

from agent_core.cases import Message, Role, SupportCase, SupportCases
from agent_core.port import CommercePort
from agent_core.prompt import SystemPrompt, system_prompt
from agent_core.records import Records, ToolExecution, Verification
from agent_core.tools import TOOLS, EndTurnError, ToolWrapper
from agent_core.tracing import NoTracing, Tracing
from agent_core.turn_context import TurnContext


@dataclass(frozen=True)
class Turn:
    case_id: UUID
    reply: Message


class TurnFailedError(RuntimeError):
    """The turn produced no reply. The shopper's message stays, for a retry."""

    def __init__(self, case_id: UUID) -> None:
        super().__init__(f"the turn on case {case_id} produced no reply")
        self.case_id = case_id


_MODEL_MESSAGE: dict[Role, type[HumanMessage | AIMessage | SystemMessage]] = {
    "shopper": HumanMessage,
    "agent": AIMessage,
    "system": SystemMessage,
}


def to_model_messages(history: list[Message]) -> list[AnyMessage | dict[str, Any]]:
    """The stored conversation in the model's terms."""
    return [_MODEL_MESSAGE[message.role](content=message.content) for message in history]


class SupportAgent:
    def __init__(
        self,
        database_url: str,
        model: BaseChatModel,
        port: CommercePort,
        *,
        prompt: SystemPrompt | None = None,
        tracing: Tracing | None = None,
        read_retry_delay_seconds: float = 0.5,
    ) -> None:
        self._tracing = tracing or NoTracing()
        self._cases = SupportCases(database_url)
        self._records = Records(database_url)
        self.prompt = prompt or system_prompt()
        wrapper = ToolWrapper(port, self._records, retry_delay_seconds=read_retry_delay_seconds)
        self._graph = create_agent(
            model,
            tools=TOOLS,
            system_prompt=self.prompt.text,
            middleware=[wrapper],
            context_schema=TurnContext,
        )

    async def open_case(self, message: str, correlation_id: UUID) -> Turn:
        """Opens a case with the shopper's first message and answers it.

        If the answer fails, the case stays, with the message, for a retry.
        """
        case_id = await self._cases.create(correlation_id)
        return await self.take_turn(case_id, message, correlation_id)

    async def take_turn(
        self, case_id: UUID, message: str, correlation_id: UUID, *, retry: bool = False
    ) -> Turn:
        """Answers one shopper message on an open case.

        `retry` sends again a message whose reply the shopper never saw: it
        is answered without being stored twice, and a reply already stored
        for it is returned as it is.

        Raises `CaseNotFoundError` for an unknown case, `CaseNotOpenError`
        when the case is not `open`, and `TurnFailedError` when no reply came.
        """
        begun = await self._cases.begin_turn(case_id, message, correlation_id, retry=retry)
        if begun.answered:
            return Turn(case_id=case_id, reply=begun.answered)
        try:
            reply_text = await self._answer(case_id, message, correlation_id, begun.history)
        except Exception as error:
            await self._cases.abandon_turn(case_id)
            raise TurnFailedError(case_id) from error
        except BaseException:
            await self._cases.abandon_turn(case_id)
            raise
        reply = await self._cases.finish_turn(case_id, reply_text, correlation_id)
        return Turn(case_id=case_id, reply=reply)

    async def _answer(
        self, case_id: UUID, message: str, correlation_id: UUID, history: list[Message]
    ) -> str:
        """The loop's reply to the history, traced as one turn."""
        with self._tracing.turn(
            case_id=case_id, correlation_id=correlation_id, message=message
        ) as traced:
            state: InputAgentState = {"messages": to_model_messages(history)}
            context = TurnContext(case_id=case_id, correlation_id=correlation_id)
            try:
                result = await self._graph.ainvoke(
                    state, context=context, config={"callbacks": traced.callbacks}
                )
                traced.reply = str(result["messages"][-1].text)
            except EndTurnError as end:
                # A fixed reply from the tool wrapper. The case stays open.
                traced.reply = end.reply
            return traced.reply

    async def messages(self, case_id: UUID) -> list[Message]:
        """The case's conversation, oldest first."""
        return await self._cases.messages(case_id)

    async def case(self, case_id: UUID) -> SupportCase:
        return await self._cases.get(case_id)

    async def verifications(self, case_id: UUID) -> list[Verification]:
        """Every verification attempt on the case, oldest first."""
        return await self._records.verifications(case_id)

    async def tool_executions(self, case_id: UUID) -> list[ToolExecution]:
        """Every tool call on the case, oldest first."""
        return await self._records.executions(case_id)
