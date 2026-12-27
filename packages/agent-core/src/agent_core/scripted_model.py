"""A chat model that replies from a script: free, repeatable, no network.

Tests use it to drive the real agent loop, and the service uses it until the
LiteLLM proxy is wired in. With `record`, it keeps what it was shown, so a
test can check exactly which conversation reached the model. The service
leaves it off: a long-lived model would hold every conversation in memory.
"""

import asyncio
from collections.abc import Callable, Sequence
from typing import Annotated, Any
from uuid import uuid4

from langchain_core.callbacks import (
    AsyncCallbackManagerForLLMRun,
    CallbackManagerForLLMRun,
)
from langchain_core.exceptions import ModelError
from langchain_core.language_models import BaseChatModel, LanguageModelInput
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from pydantic import ConfigDict, Field, PrivateAttr


def tool_call(name: str, **args: Any) -> AIMessage:
    """A scripted reply that calls one tool with these arguments."""
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args, "id": f"call_{uuid4().hex}"}]
    )


class ScriptExhaustedError(ModelError):
    """The model was called more times than its script has replies.

    Never retried: asking again never adds a reply to the script.
    """


class ScriptedModelError(RuntimeError):
    """A failure scripted in place of a reply, such as a provider timing out."""


class ScriptedChatModel(BaseChatModel):
    """Replies with the next scripted reply on each call.

    A reply is text, or an `AIMessage` such as one from `tool_call`, or an
    exception, which that call raises. With `repeat`, the last reply is given
    again once the script runs out, instead of failing. With `delay_seconds`,
    each call waits that long first, as a slow model would.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    # Left to right: an exception must never be parsed as a message.
    replies: list[Annotated[Exception | str | AIMessage, Field(union_mode="left_to_right")]]
    repeat: bool = False
    record: bool = False
    delay_seconds: float = 0
    # Every call's input, oldest first, when `record` is on.
    calls: list[list[BaseMessage]] = Field(default_factory=list)
    _next: int = PrivateAttr(default=0)

    def __init__(
        self,
        replies: Sequence[str | AIMessage | Exception],
        *,
        repeat: bool = False,
        record: bool = False,
        delay_seconds: float = 0,
        **kwargs: Any,
    ) -> None:
        super().__init__(
            replies=list(replies),
            repeat=repeat,
            record=record,
            delay_seconds=delay_seconds,
            **kwargs,
        )

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        if self.record:
            self.calls.append(list(messages))
        if self._next >= len(self.replies):
            if not (self.repeat and self.replies):
                raise ScriptExhaustedError(f"no reply scripted for call {self._next + 1}")
            reply = self.replies[-1]
        else:
            reply = self.replies[self._next]
        self._next += 1
        if isinstance(reply, Exception):
            raise reply
        message = AIMessage(content=reply) if isinstance(reply, str) else reply.model_copy()
        return ChatResult(generations=[ChatGeneration(message=message)])

    async def _agenerate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        # Awaited, not slept in a thread, so a turn's time budget can cut it short.
        if self.delay_seconds:
            await asyncio.sleep(self.delay_seconds)
        return self._generate(messages, stop, **kwargs)

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type | Callable[..., Any] | BaseTool],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> Runnable[LanguageModelInput, AIMessage]:
        # The script decides what is said, so the tools change nothing.
        return self
