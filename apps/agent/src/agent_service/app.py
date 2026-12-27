"""The FastAPI application: health endpoints, the case endpoints and wiring."""

import asyncio
import hmac
import logging
from collections.abc import Callable
from datetime import datetime
from typing import Annotated
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, status
from fastapi.responses import JSONResponse
from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field

from agent_core import (
    Budgets,
    CaseClosedError,
    CaseNotFoundError,
    CaseNotOpenError,
    CaseStatus,
    CommercePort,
    HttpCommercePort,
    LangfuseTracing,
    Message,
    Role,
    SupportAgent,
    Tracing,
    Turn,
)
from agent_service.model import chat_model, proxy_answers
from agent_service.settings import MIN_SECRET_LENGTH, Settings

logger = logging.getLogger(__name__)

# One shopper message. Longer ones are refused before any model call.
MAX_MESSAGE_LENGTH = 4000


async def database_answers(settings: Settings) -> bool:
    """Whether the agent database answers `select 1` within the timeout."""
    timeout = settings.ready_timeout_seconds
    try:
        async with await psycopg.AsyncConnection.connect(
            str(settings.database_url),
            connect_timeout=max(1, round(timeout)),
            options=f"-c statement_timeout={round(timeout * 1000)}",
        ) as connection:
            await connection.execute("select 1")
    except psycopg.Error as error:
        # The reason goes to the log only: the response names no host or role.
        logger.warning("agent database check failed: %s", error)
        return False
    return True


class ShopperMessage(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)


class ShopperMessageOnCase(ShopperMessage):
    # The shopper sends again a message whose reply they never saw.
    retry: bool = False


class MessageOut(BaseModel):
    id: UUID
    role: Role
    content: str
    created_at: datetime

    @classmethod
    def of(cls, message: Message) -> "MessageOut":
        return cls(
            id=message.id,
            role=message.role,
            content=message.content,
            created_at=message.created_at,
        )


class TurnOut(BaseModel):
    case_id: UUID
    reply: MessageOut
    # The case's status after the turn: `open` or `handed_off`, or, for a retry
    # already answered, whatever status the case was left in.
    status: CaseStatus

    @classmethod
    def of(cls, turn: Turn) -> "TurnOut":
        return cls(case_id=turn.case_id, reply=MessageOut.of(turn.reply), status=turn.status)


class MessagesOut(BaseModel):
    case_id: UUID
    status: CaseStatus
    messages: list[MessageOut]


def closed(error: CaseClosedError) -> HTTPException:
    # 410: the case takes no more messages, and the storefront opens the next
    # one itself, through its Turnstile check and its limit on new cases.
    return HTTPException(status.HTTP_410_GONE, f"case is {error.status}")


def still_answering() -> HTTPException:
    # 409: a turn runs on the case, and there is no queue. The message is not
    # stored; the widget asks the shopper to wait for the reply.
    return HTTPException(status.HTTP_409_CONFLICT, "still answering")


def require_storefront_secret(settings: Settings) -> Callable[[str | None], None]:
    """A dependency that refuses any request without the storefront's secret."""
    expected = settings.storefront_secret.get_secret_value().encode()

    def check(authorization: Annotated[str | None, Header()] = None) -> None:
        scheme, _, given = (authorization or "").partition(" ")
        if (
            len(expected) < MIN_SECRET_LENGTH
            or scheme.lower() != "bearer"
            or not hmac.compare_digest(given.encode(), expected)
        ):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing or wrong secret")

    return check


CorrelationId = Annotated[UUID, Header(alias="x-correlation-id")]


def case_routes(settings: Settings, agent: SupportAgent) -> APIRouter:
    router = APIRouter(dependencies=[Depends(require_storefront_secret(settings))])

    @router.post("/cases", status_code=status.HTTP_201_CREATED)
    async def open_case(body: ShopperMessage, correlation_id: CorrelationId) -> TurnOut:
        return TurnOut.of(await agent.open_case(body.message, correlation_id))

    @router.post("/cases/{case_id}/messages")
    async def send_message(
        case_id: UUID, body: ShopperMessageOnCase, correlation_id: CorrelationId
    ) -> TurnOut:
        try:
            turn = await agent.take_turn(
                case_id, body.message, correlation_id, retry=body.retry, open_new_case=False
            )
        except CaseNotFoundError:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no such case") from None
        except CaseNotOpenError:
            raise still_answering() from None
        except CaseClosedError as error:
            raise closed(error) from None
        return TurnOut.of(turn)

    @router.get("/cases/{case_id}/messages")
    async def read_messages(case_id: UUID) -> MessagesOut:
        try:
            case = await agent.case(case_id)
            messages = await agent.messages(case_id)
        except CaseNotFoundError:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no such case") from None
        return MessagesOut(
            case_id=case_id, status=case.status, messages=[MessageOut.of(m) for m in messages]
        )

    @router.post("/cases/{case_id}/handoff")
    async def hand_off(case_id: UUID, correlation_id: CorrelationId) -> TurnOut:
        """The "talk to a person" button: a handoff with no model call."""
        try:
            turn = await agent.hand_off(case_id, correlation_id)
        except CaseNotFoundError:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no such case") from None
        except CaseNotOpenError:
            raise still_answering() from None
        except CaseClosedError as error:
            raise closed(error) from None
        return TurnOut.of(turn)

    return router


def commerce_port(settings: Settings) -> CommercePort:
    return HttpCommercePort(
        str(settings.commerce_url),
        settings.support_secret.get_secret_value(),
        timeout_seconds=settings.commerce_timeout_seconds,
    )


def tracing(settings: Settings) -> Tracing | None:
    """Masked traces to Langfuse, or None when its keys are absent."""
    if not settings.tracing_enabled:
        return None
    return LangfuseTracing(
        settings.langfuse_public_key,
        settings.langfuse_secret_key.get_secret_value(),
        base_url=str(settings.langfuse_base_url).rstrip("/"),
        environment=settings.langfuse_environment,
    )


def create_app(
    settings: Settings, model: BaseChatModel | None = None, port: CommercePort | None = None
) -> FastAPI:
    """The service. Without a model or a port, it uses the ones the settings choose."""
    app = FastAPI(title="Support agent", docs_url=None, redoc_url=None, openapi_url=None)
    agent = SupportAgent(
        str(settings.database_url),
        model or chat_model(settings),
        port or commerce_port(settings),
        tracing=tracing(settings),
        # The proxy retries model calls (ADR 0009); the agent doesn't on top of it.
        budgets=Budgets(model_retries=0),
    )

    async def readiness_checks() -> dict[str, bool]:
        # Side by side, so the healthcheck's wait covers the slowest, not the sum.
        if settings.model != "proxy":
            return {"database": await database_answers(settings)}
        database, proxy = await asyncio.gather(database_answers(settings), proxy_answers(settings))
        return {"database": database, "proxy": proxy}

    @app.get("/health/live")
    async def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready")
    async def ready() -> JSONResponse:
        checks = {
            name: "ok" if answers else "unavailable"
            for name, answers in (await readiness_checks()).items()
        }
        healthy = all(result == "ok" for result in checks.values())
        return JSONResponse(
            {"status": "ok" if healthy else "unavailable", "checks": checks},
            status_code=200 if healthy else 503,
        )

    app.include_router(case_routes(settings, agent))
    return app
