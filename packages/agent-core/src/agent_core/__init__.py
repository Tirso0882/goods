"""The support agent's core. It imports nothing from Medusa or the web shell."""

from agent_core.agent import SupportAgent, Turn
from agent_core.budgets import Budget, BudgetExceededError, Budgets
from agent_core.cases import (
    CaseClosedError,
    CaseNotFoundError,
    CaseNotOpenError,
    CaseStatus,
    HandedOffCase,
    Message,
    Role,
    SupportCase,
)
from agent_core.fake_port import FakeCommercePort, FakeOrder
from agent_core.handoff import (
    AGENT_FAILURE_REPLY,
    BUDGET_EXCEEDED_REPLY,
    HANDOFF_PRIORITY,
    HANDOFF_REPLY,
    HandoffPriority,
    HandoffReason,
)
from agent_core.http_port import HttpCommercePort
from agent_core.port import CommercePort
from agent_core.prompt import SYSTEM_PROMPT_VERSION, SystemPrompt, system_prompt
from agent_core.records import ToolExecution, TurnOutcome, TurnUsage, Verification
from agent_core.scripted_model import (
    ScriptedChatModel,
    ScriptedModelError,
    ScriptExhaustedError,
    tool_call,
)
from agent_core.tracing import LangfuseTracing, NoTracing, TracedTurn, Tracing

__all__ = [
    "AGENT_FAILURE_REPLY",
    "BUDGET_EXCEEDED_REPLY",
    "HANDOFF_PRIORITY",
    "HANDOFF_REPLY",
    "SYSTEM_PROMPT_VERSION",
    "Budget",
    "BudgetExceededError",
    "Budgets",
    "CaseClosedError",
    "CaseNotFoundError",
    "CaseNotOpenError",
    "CaseStatus",
    "CommercePort",
    "FakeCommercePort",
    "FakeOrder",
    "HandedOffCase",
    "HandoffPriority",
    "HandoffReason",
    "HttpCommercePort",
    "LangfuseTracing",
    "Message",
    "NoTracing",
    "Role",
    "ScriptExhaustedError",
    "ScriptedChatModel",
    "ScriptedModelError",
    "SupportAgent",
    "SupportCase",
    "SystemPrompt",
    "ToolExecution",
    "TracedTurn",
    "Tracing",
    "Turn",
    "TurnOutcome",
    "TurnUsage",
    "Verification",
    "system_prompt",
    "tool_call",
]
