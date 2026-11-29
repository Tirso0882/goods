"""The support agent's core. It imports nothing from Medusa or the web shell."""

from agent_core.agent import SupportAgent, Turn, TurnFailedError
from agent_core.cases import (
    CaseNotFoundError,
    CaseNotOpenError,
    CaseStatus,
    Message,
    Role,
    SupportCase,
)
from agent_core.fake_port import FakeCommercePort, FakeOrder
from agent_core.http_port import HttpCommercePort
from agent_core.port import CommercePort
from agent_core.prompt import SYSTEM_PROMPT_VERSION, SystemPrompt, system_prompt
from agent_core.records import ToolExecution, Verification
from agent_core.scripted_model import ScriptedChatModel, ScriptExhaustedError, tool_call
from agent_core.tracing import LangfuseTracing, NoTracing, TracedTurn, Tracing

__all__ = [
    "SYSTEM_PROMPT_VERSION",
    "CaseNotFoundError",
    "CaseNotOpenError",
    "CaseStatus",
    "CommercePort",
    "FakeCommercePort",
    "FakeOrder",
    "HttpCommercePort",
    "LangfuseTracing",
    "Message",
    "NoTracing",
    "Role",
    "ScriptExhaustedError",
    "ScriptedChatModel",
    "SupportAgent",
    "SupportCase",
    "SystemPrompt",
    "ToolExecution",
    "TracedTurn",
    "Tracing",
    "Turn",
    "TurnFailedError",
    "Verification",
    "system_prompt",
    "tool_call",
]
