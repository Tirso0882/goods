"""Traces of turns, masked, for Langfuse (docs/design.md#personal-data).

One turn is one trace. Its ID is the turn's correlation ID, the one on the
turn's rows in the agent database, so a trace and its rows find each other.
The trace holds the turn's model calls and tool calls, and its session is the
support case.

Every value goes through `masking.mask` twice: when the observation is made,
and again on every span attribute just before export. An error is traced by
its name only, since the export pass can't reach a span's status. No email,
name, street address, postcode or phone number leaves the stack, and no
secret or grant.

Tracing is optional: without it, a turn runs the same and sends nothing. The
eval report's numbers never come from here, but from the agent's own records.
"""

from collections.abc import Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from typing import Literal, Protocol
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langfuse import Langfuse, propagate_attributes
from langfuse.langchain import CallbackHandler
from langfuse.types import (
    AttributeValue,
    MaskOtelSpansParams,
    MaskOtelSpansResult,
    OtelSpanIdentifier,
    OtelSpanPatch,
)
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SpanExporter

from agent_core.masking import mask

# Langfuse Cloud's EU region.
LANGFUSE_CLOUD_EU = "https://cloud.langfuse.com"


@dataclass
class TracedTurn:
    """What the loop needs to trace one turn, and where the reply goes."""

    callbacks: list[BaseCallbackHandler] = field(default_factory=list)
    reply: str | None = None


class Tracing(Protocol):
    """Traces one turn at a time."""

    def turn(
        self, *, case_id: UUID, correlation_id: UUID, message: str
    ) -> AbstractContextManager[TracedTurn]: ...


class NoTracing:
    """Tracing off: a turn carries no callbacks, and nothing is sent."""

    @contextmanager
    def turn(self, *, case_id: UUID, correlation_id: UUID, message: str) -> Iterator[TracedTurn]:
        yield TracedTurn()


def _mask_data(*, data: object, **_: object) -> object:
    return mask(data)


def _mask_attribute(value: AttributeValue) -> AttributeValue:
    if isinstance(value, str):
        return mask(value)
    if isinstance(value, Sequence) and all(isinstance(item, str) for item in value):
        return [mask(str(item)) for item in value]
    return value


def mask_spans(*, params: MaskOtelSpansParams) -> MaskOtelSpansResult:
    """The export-stage pass: every string attribute of every span, masked."""
    patches: dict[OtelSpanIdentifier, OtelSpanPatch] = {}
    for identifier, span in params.spans.items():
        changed = {
            key: masked
            for key, value in span.attributes.items()
            if (masked := _mask_attribute(value)) != value
        }
        if changed:
            patches[identifier] = OtelSpanPatch(set_attributes=changed)
    return MaskOtelSpansResult(span_patches=patches)


class _CallbackHandler(CallbackHandler):
    """Langfuse's LangChain handler, tracing an error by its name only.

    The handler puts an error's message in the span's OpenTelemetry status,
    which `mask_spans` can't reach, and a model provider's error can quote the
    request it refused.
    """

    def _get_error_level_and_status_message(
        self, error: BaseException
    ) -> tuple[Literal["DEFAULT", "ERROR"], str]:
        level, _ = super()._get_error_level_and_status_message(error)
        return level, type(error).__name__


class LangfuseTracing:
    """Masked traces to a Langfuse project.

    It keeps its own OpenTelemetry tracer provider, so it neither takes over
    nor sends anything another part of the process traces. `span_exporter`
    replaces the export to Langfuse, for tests.
    """

    def __init__(
        self,
        public_key: str,
        secret_key: str,
        *,
        base_url: str = LANGFUSE_CLOUD_EU,
        environment: str | None = None,
        release: str | None = None,
        span_exporter: SpanExporter | None = None,
    ) -> None:
        self._public_key = public_key
        self._client = Langfuse(
            public_key=public_key,
            secret_key=secret_key,
            base_url=base_url,
            environment=environment,
            release=release,
            mask=_mask_data,
            mask_otel_spans=mask_spans,
            tracer_provider=TracerProvider(),
            span_exporter=span_exporter,
        )

    @contextmanager
    def turn(self, *, case_id: UUID, correlation_id: UUID, message: str) -> Iterator[TracedTurn]:
        """One trace for the turn, with the correlation ID as its ID."""
        failure: BaseException | None = None
        identifiers = {"case_id": str(case_id), "correlation_id": str(correlation_id)}
        with (
            self._client.start_as_current_observation(
                name="turn",
                as_type="agent",
                trace_context={"trace_id": correlation_id.hex},
                input=message,
                metadata=identifiers,
            ) as span,
            propagate_attributes(session_id=str(case_id), trace_name="turn", metadata=identifiers),
        ):
            traced = TracedTurn(callbacks=[_CallbackHandler(public_key=self._public_key)])
            try:
                yield traced
            except BaseException as error:
                # The error's name only: its message could hold anything, and an
                # exception escaping the span would be exported unmasked.
                span.update(level="ERROR", status_message=type(error).__name__)
                failure = error
            else:
                span.update(output=traced.reply)
        if failure is not None:
            raise failure

    def flush(self) -> None:
        """Sends every finished span now, rather than with the next batch."""
        self._client.flush()

    def shutdown(self) -> None:
        self._client.shutdown()
