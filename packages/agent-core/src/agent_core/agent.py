"""The entry point for one turn: a shopper message in, the agent's reply out.

The loop is LangChain's `create_agent` (ADR 0012). The chat model and the
commerce port are passed in, so tests can run a scripted model and a fake port.
Tracing is passed in too, and is off without it.

Every turn ends, whatever the model does. A budget, a failed model or a crash
ends it with a fixed apology and a handoff; a second message while it runs is
refused. Each turn leaves a usage record.
"""

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from langchain.agents import create_agent
from langchain.agents.middleware import InputAgentState
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage

from agent_core.budgets import (
    BudgetExceededError,
    Budgets,
    as_budget_exceeded,
    budget_middleware,
)
from agent_core.cases import (
    CaseClosedError,
    CaseStatus,
    HandedOffCase,
    Message,
    Role,
    SupportCase,
    SupportCases,
)
from agent_core.handoff import (
    AGENT_FAILURE_REPLY,
    BUDGET_EXCEEDED_REPLY,
    HANDOFF_REPLY,
    HandOffError,
)
from agent_core.port import CommercePort
from agent_core.prompt import SystemPrompt, system_prompt
from agent_core.records import Records, ToolExecution, TurnOutcome, TurnUsage, Verification
from agent_core.tools import TOOLS, EndTurnError, ModelFailureError, ToolWrapper
from agent_core.tracing import NoTracing, Tracing
from agent_core.turn_context import TurnContext

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Turn:
    case_id: UUID
    reply: Message
    # The case's status after the turn: `open` or `handed_off`, or, for a retry
    # already answered, whatever status the case was left in.
    status: CaseStatus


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
        budgets: Budgets | None = None,
    ) -> None:
        self._tracing = tracing or NoTracing()
        self._budgets = budgets or Budgets()
        self._cases = SupportCases(database_url)
        self._records = Records(database_url)
        self.prompt = prompt or system_prompt()
        wrapper = ToolWrapper(port, self._records, retry_delay_seconds=read_retry_delay_seconds)
        self._graph = create_agent(
            model,
            tools=TOOLS,
            system_prompt=self.prompt.text,
            middleware=[*budget_middleware(self._budgets), wrapper],
            context_schema=TurnContext,
        )

    async def open_case(self, message: str, correlation_id: UUID) -> Turn:
        """Opens a case with the shopper's first message and answers it."""
        case_id = await self._cases.create(correlation_id)
        return await self.take_turn(case_id, message, correlation_id)

    async def take_turn(
        self,
        case_id: UUID,
        message: str,
        correlation_id: UUID,
        *,
        retry: bool = False,
        open_new_case: bool = True,
    ) -> Turn:
        """Answers one shopper message on a case.

        A message for a case that is handed off or resolved, or that has been
        idle for 24 hours, opens a new case, whose ID the turn carries. With
        `open_new_case` off it raises `CaseClosedError` instead, so the caller
        can open the case itself, through its own checks.

        `retry` sends again a message whose reply the shopper never saw: it
        is answered without being stored twice, and a reply already stored
        for it is returned as it is.

        A turn that fails ends with a fixed apology, and the case `failed`,
        then handed off as `agent_failure`; a turn a budget stops, the same
        way as `budget_exceeded`. Either way it leaves a usage record.

        Raises `CaseNotFoundError` for an unknown case and `CaseNotOpenError`
        while another turn runs on it.
        """
        try:
            async with self._cases.turn_lock(case_id):
                try:
                    return await self._take_locked_turn(
                        case_id, message, correlation_id, retry=retry
                    )
                except BaseException:
                    # Cut short, such as by a cancelled request, at any point.
                    await self._cases.abandon_turn(case_id)
                    raise
        except CaseClosedError:
            if not open_new_case:
                raise
        return await self.open_case(message, correlation_id)

    async def _take_locked_turn(
        self, case_id: UUID, message: str, correlation_id: UUID, *, retry: bool
    ) -> Turn:
        begun = await self._cases.begin_turn(case_id, message, correlation_id, retry=retry)
        if begun.answered:
            case = await self._cases.get(case_id)
            return Turn(case_id=case_id, reply=begun.answered, status=case.status)
        context = TurnContext(case_id=case_id, correlation_id=correlation_id)
        started = time.monotonic()
        outcome: TurnOutcome = "abandoned"
        try:
            spend = await self._records.case_spend(case_id)
            context.case_tokens = spend.tokens
            if spend.turns >= self._budgets.turns_per_case:
                raise BudgetExceededError("case_turns")
            reply_text, answered = await self._answer(context, message, begun.history)
            reply = await self._cases.finish_turn(case_id, reply_text, correlation_id)
            # Set only once it is true: what fails before this is still `abandoned`.
            outcome = answered
            return Turn(case_id=case_id, reply=reply, status="open")
        except HandOffError as handoff:
            reply = await self._cases.hand_off_turn(
                case_id, handoff.reason, handoff.reply, correlation_id
            )
            outcome = "handed_off"
            return Turn(case_id=case_id, reply=reply, status="handed_off")
        except Exception as error:
            reason, apology = self._explain_failure(error, context)
            reply = await self._cases.fail_turn(case_id, reason, apology, correlation_id)
            outcome = reason
            return Turn(case_id=case_id, reply=reply, status="handed_off")
        finally:
            await self._record_usage(context, outcome, started)

    @staticmethod
    def _explain_failure(
        error: Exception, context: TurnContext
    ) -> tuple[Literal["budget_exceeded", "agent_failure"], str]:
        """Why the turn failed, logged and noted for its usage record, and the shopper's apology."""
        budget = as_budget_exceeded(error)
        if budget is not None:
            logger.warning(
                "turn %s on case %s stopped: %s", context.correlation_id, context.case_id, budget
            )
            context.errors.append(f"budget_exceeded:{budget.budget}")
            return "budget_exceeded", BUDGET_EXCEEDED_REPLY
        # The model or a tool failed after its retries, or the code did.
        logger.error(
            "turn %s on case %s failed", context.correlation_id, context.case_id, exc_info=error
        )
        context.errors.append(f"agent_failure:{type(error).__name__}")
        return "agent_failure", AGENT_FAILURE_REPLY

    async def _record_usage(
        self, context: TurnContext, outcome: TurnOutcome, started: float
    ) -> None:
        """Stores the turn's usage. A failure is logged: it must not cost the shopper the reply."""
        try:
            await self._records.record_turn_usage(
                case_id=context.case_id,
                correlation_id=context.correlation_id,
                outcome=outcome,
                model_calls=context.model_calls,
                tool_calls=context.tool_calls,
                input_tokens=context.input_tokens,
                output_tokens=context.output_tokens,
                latency_ms=round((time.monotonic() - started) * 1000),
                errors=context.errors,
            )
        except Exception:
            logger.exception(
                "usage of turn %s on case %s not recorded", context.correlation_id, context.case_id
            )

    async def hand_off(self, case_id: UUID, correlation_id: UUID) -> Turn:
        """Hands the case off because the shopper asked for a person, with no model call.

        This is the widget's "talk to a person" button. On a case already
        handed off it changes nothing. Raises `CaseNotFoundError`,
        `CaseNotOpenError` while a turn runs, and `CaseClosedError` on a
        resolved case.
        """
        async with self._cases.turn_lock(case_id):
            status, reply = await self._cases.request_handoff(
                case_id, "wants_human", HANDOFF_REPLY, correlation_id
            )
        return Turn(case_id=case_id, reply=reply, status=status)

    async def handed_off_cases(self) -> list[HandedOffCase]:
        """Every case waiting for a person, the most urgent first."""
        return await self._cases.handed_off()

    async def _answer(
        self, context: TurnContext, message: str, history: list[Message]
    ) -> tuple[str, Literal["answered", "ended"]]:
        """The loop's reply to the history, traced as one turn, and how it came about.

        Raises `BudgetExceededError` when the turn runs out of time, and
        `ModelFailureError` when the model has nothing to say.
        """
        with self._tracing.turn(
            case_id=context.case_id, correlation_id=context.correlation_id, message=message
        ) as traced:
            state: InputAgentState = {"messages": to_model_messages(history)}
            try:
                async with asyncio.timeout(self._budgets.seconds_per_turn) as timer:
                    result = await self._graph.ainvoke(
                        state, context=context, config={"callbacks": traced.callbacks}
                    )
                reply = str(result["messages"][-1].text)
                if not reply.strip():
                    # Stored, it would leave the shopper with a blank answer.
                    raise ModelFailureError("the model ended the turn with an empty reply")
                traced.reply = reply
                return reply, "answered"
            except EndTurnError as end:
                # A fixed reply from the tool wrapper. The case stays open.
                traced.reply = end.reply
                return end.reply, "ended"
            except TimeoutError:
                if timer.expired():
                    raise BudgetExceededError("turn_time") from None
                raise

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

    async def turn_usage(self, case_id: UUID) -> list[TurnUsage]:
        """Every turn's usage record on the case, oldest first."""
        return await self._records.turn_usage(case_id)
