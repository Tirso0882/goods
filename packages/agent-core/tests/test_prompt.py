"""The system prompt: a versioned file whose hash the eval runner records."""

import hashlib
from importlib.resources import files
from uuid import uuid4

from langchain_core.messages import SystemMessage

from agent_core import (
    SYSTEM_PROMPT_VERSION,
    FakeCommercePort,
    ScriptedChatModel,
    SupportAgent,
    system_prompt,
)


def test_the_prompt_is_the_versioned_file_and_its_hash_is_the_files() -> None:
    file = files("agent_core.prompts").joinpath(f"system-{SYSTEM_PROMPT_VERSION}.md")

    prompt = system_prompt()

    assert prompt.version == SYSTEM_PROMPT_VERSION
    assert prompt.text == file.read_text("utf-8")
    assert prompt.sha256 == hashlib.sha256(file.read_bytes()).hexdigest()


def test_the_prompt_asks_for_the_shoppers_language_and_only_what_a_tool_returned() -> None:
    text = system_prompt().text

    assert "Polish" in text
    assert "English" in text
    assert "State only what a tool returned" in text
    for after_sale in ("return_in_progress", "exchanged", "replacement_sent"):
        assert after_sale in text


async def test_the_model_is_given_the_prompt_and_the_agent_names_its_version(
    database_url: str,
) -> None:
    model = ScriptedChatModel(["Hello"], record=True)
    agent = SupportAgent(database_url, model, FakeCommercePort())

    await agent.open_case("Hi", correlation_id=uuid4())

    [seen] = model.calls
    assert isinstance(seen[0], SystemMessage)
    assert seen[0].text == system_prompt().text
    assert agent.prompt.sha256 == system_prompt().sha256


def test_the_prompt_names_every_model_set_handoff_reason_and_refuses_unrelated_requests() -> None:
    text = system_prompt().text

    for reason in ("complaint", "order_problem", "wants_human", "policy_question", "out_of_scope"):
        assert f"`{reason}`" in text
    for code_set in ("verification_locked", "budget_exceeded", "agent_failure"):
        assert code_set not in text
    assert "unrelated to the store" in text
    assert "Never hand that off" in text
