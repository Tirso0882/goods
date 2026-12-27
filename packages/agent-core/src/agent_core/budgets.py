"""The budgets that stop a turn, and the middleware that counts against them.

Per turn: 8 model calls, 6 tool calls and 60 seconds. Per support case: 30
turns and 150,000 tokens (docs/design.md, "Budgets"). Hitting one stops the
turn, which hands the case off as `budget_exceeded`.

The call limits are `create_agent`'s own middleware. The case's tokens are
checked here, before each model call, from the case's usage records and the
turn's calls so far. A model call that fails is retried 3 times, also by
`create_agent`'s middleware; a budget never is.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal
from uuid import uuid4

from langchain.agents.middleware import (
    AgentMiddleware,
    AgentState,
    ModelCallLimitMiddleware,
    ModelRequest,
    ModelResponse,
    ModelRetryMiddleware,
    ToolCallLimitMiddleware,
)
from langchain.agents.middleware.model_call_limit import ModelCallLimitExceededError
from langchain.agents.middleware.tool_call_limit import ToolCallLimitExceededError
from langchain_core.exceptions import ModelError
from langchain_core.messages import AIMessage
from langchain_core.messages.tool import tool_call
from langgraph.runtime import Runtime

from agent_core.turn_context import TurnContext, turn_context

Budget = Literal["model_calls", "tool_calls", "turn_time", "case_turns", "case_tokens"]


@dataclass(frozen=True)
class Budgets:
    """The limits a turn runs under. Tests lower them to force a stop."""

    # Calls the model answered. A failed attempt counts against its own retries.
    model_calls_per_turn: int = 8
    tool_calls_per_turn: int = 6
    seconds_per_turn: float = 60.0
    turns_per_case: int = 30
    tokens_per_case: int = 150_000
    # Retries after a model call's first attempt.
    model_retries: int = 3
    # The wait before the first retry, doubled for each one after it.
    model_retry_delay_seconds: float = 1.0


class BudgetExceededError(Exception):
    """A budget stopped the turn. `budget` names which one."""

    def __init__(self, budget: Budget) -> None:
        super().__init__(f"the {budget} budget is spent")
        self.budget = budget


def as_budget_exceeded(error: BaseException) -> BudgetExceededError | None:
    """The budget a call limit's own error stands for, if it is one."""
    if isinstance(error, BudgetExceededError):
        return error
    if isinstance(error, ModelCallLimitExceededError):
        return BudgetExceededError("model_calls")
    if isinstance(error, ToolCallLimitExceededError):
        return BudgetExceededError("tool_calls")
    return None


def _with_malformed_calls(message: AIMessage) -> AIMessage:
    """The message with each tool call that isn't JSON as a call that fails its schema.

    LangChain sets such a call aside, and the loop would end the turn there,
    with no reply. As a call, it reaches the tool wrapper, which returns the
    error to the model once. The raw text is left out: it can hold an email
    address or a postcode.
    """
    if not message.invalid_tool_calls:
        return message
    malformed = [
        tool_call(
            name=call["name"] or "unknown",
            args={"malformed_json": True},
            id=call["id"] or f"call_{uuid4().hex}",
        )
        for call in message.invalid_tool_calls
    ]
    return message.model_copy(
        update={"tool_calls": [*message.tool_calls, *malformed], "invalid_tool_calls": []}
    )


class UsageCounter(AgentMiddleware[AgentState[Any], TurnContext, Any]):
    """Counts each model call attempt and its tokens, and stops a case out of tokens.

    It also hands malformed tool calls on to the tool wrapper.
    """

    def __init__(self, tokens_per_case: int) -> None:
        super().__init__()
        self._tokens_per_case = tokens_per_case

    async def abefore_model(
        self, state: AgentState[Any], runtime: Runtime[TurnContext]
    ) -> dict[str, Any] | None:
        context = turn_context(runtime.context)
        if context.case_tokens + context.tokens >= self._tokens_per_case:
            raise BudgetExceededError("case_tokens")
        return None

    async def awrap_model_call(
        self,
        request: ModelRequest[TurnContext],
        handler: Callable[[ModelRequest[TurnContext]], Awaitable[ModelResponse[Any]]],
    ) -> ModelResponse[Any] | AIMessage:
        context = turn_context(request.runtime.context)
        context.model_calls += 1
        try:
            response = await handler(request)
        except Exception as error:
            context.errors.append(f"model_call_failed:{type(error).__name__}")
            raise
        for message in response.result:
            if isinstance(message, AIMessage) and message.usage_metadata:
                context.input_tokens += message.usage_metadata["input_tokens"]
                context.output_tokens += message.usage_metadata["output_tokens"]
        response.result = [
            _with_malformed_calls(message) if isinstance(message, AIMessage) else message
            for message in response.result
        ]
        return response


def _retryable(error: Exception) -> bool:
    """A failed model call is retried, unless a budget stopped it or asking again can't help."""
    if as_budget_exceeded(error) is not None:
        return False
    # Such as a refused key or an invalid request: the model's own classification.
    if isinstance(error, ModelError):
        return error.is_retryable
    return True


def budget_middleware(budgets: Budgets) -> list[AgentMiddleware[Any, Any, Any]]:
    """The loop's call limits, model retries and usage counting, outermost first."""
    return [
        # No checkpointer: a run is one turn, so the run limits are the turn's.
        ModelCallLimitMiddleware(run_limit=budgets.model_calls_per_turn, exit_behavior="error"),
        ToolCallLimitMiddleware(run_limit=budgets.tool_calls_per_turn, exit_behavior="error"),
        ModelRetryMiddleware(
            max_retries=budgets.model_retries,
            retry_on=_retryable,
            on_failure="error",
            initial_delay=budgets.model_retry_delay_seconds,
            jitter=False,
        ),
        # Inside the retries, so it counts every attempt.
        UsageCounter(budgets.tokens_per_case),
    ]
