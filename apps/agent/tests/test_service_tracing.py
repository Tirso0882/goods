"""Tracing in the service: on with both Langfuse keys, off and silent without them."""

import logging
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from agent_core import LangfuseTracing, ScriptedChatModel
from agent_service.app import create_app, tracing
from agent_service.settings import Settings

SECRET = "storefront-secret-0123456789abcdef"
PUBLIC_KEY = "pk-lf-test-0123456789abcdef"
SECRET_KEY = "sk-lf-test-0123456789abcdef"
UNREACHABLE = "postgresql://agent:agent@127.0.0.1:1/agent"


def test_without_keys_a_turn_is_answered_sends_nothing_and_logs_no_error(
    database_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    settings = Settings(database_url=database_url, storefront_secret=SECRET)
    app = TestClient(create_app(settings, model=ScriptedChatModel(["Hello."], repeat=True)))
    headers = {"authorization": f"Bearer {SECRET}", "x-correlation-id": str(uuid4())}

    with caplog.at_level(logging.DEBUG):
        response = app.post("/cases", json={"message": "Where is my order?"}, headers=headers)

    assert response.status_code == 201
    assert response.json()["reply"]["content"] == "Hello."
    assert tracing(settings) is None
    assert [record for record in caplog.records if record.name.startswith("langfuse")] == []
    assert [record for record in caplog.records if record.levelno >= logging.WARNING] == []


def test_with_both_keys_turns_are_traced() -> None:
    settings = Settings(
        database_url=UNREACHABLE,
        langfuse_public_key=PUBLIC_KEY,
        langfuse_secret_key=SECRET_KEY,
    )

    traced = tracing(settings)

    assert isinstance(traced, LangfuseTracing)
    traced.shutdown()


def test_traces_go_to_langfuse_cloud_eu_by_default() -> None:
    settings = Settings(database_url=UNREACHABLE)

    assert str(settings.langfuse_base_url).rstrip("/") == "https://cloud.langfuse.com"


@pytest.mark.parametrize(
    "keys",
    [{"langfuse_public_key": PUBLIC_KEY}, {"langfuse_secret_key": SECRET_KEY}],
)
def test_one_key_without_the_other_is_refused(keys: dict[str, str]) -> None:
    given: dict[str, Any] = {"database_url": UNREACHABLE} | keys

    with pytest.raises(ValidationError, match="both"):
        Settings(**given)
