"""The case endpoints: what the storefront server calls for each turn."""

import asyncio
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from agent_core import AGENT_FAILURE_REPLY, HANDOFF_REPLY, ScriptedChatModel, ScriptedModelError
from agent_service.__main__ import handoffs
from agent_service.app import create_app
from agent_service.settings import Settings

SECRET = "storefront-secret-0123456789abcdef"
# Nothing listens on port 1: these requests must be refused before any query.
UNREACHABLE = "postgresql://agent:agent@127.0.0.1:1/agent"


def client(database_url: str, replies: list[str] | None = None) -> TestClient:
    settings = Settings(database_url=database_url, storefront_secret=SECRET)
    model = ScriptedChatModel(replies or ["Scripted reply"], repeat=True)
    return TestClient(create_app(settings, model=model))


def turn_headers(secret: str = SECRET) -> dict[str, str]:
    return {"authorization": f"Bearer {secret}", "x-correlation-id": str(uuid4())}


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/cases"),
        ("POST", f"/cases/{uuid4()}/messages"),
        ("GET", f"/cases/{uuid4()}/messages"),
        ("POST", f"/cases/{uuid4()}/handoff"),
    ],
)
@pytest.mark.parametrize("secret", [None, "wrong-secret-0123456789abcdef0123"])
def test_case_endpoints_refuse_a_request_without_the_shared_secret(
    method: str, path: str, secret: str | None
) -> None:
    headers = {"x-correlation-id": str(uuid4())}
    if secret:
        headers["authorization"] = f"Bearer {secret}"

    response = client(UNREACHABLE).request(method, path, json={"message": "Hi"}, headers=headers)

    assert response.status_code == 401


def test_every_request_is_refused_while_the_secret_is_too_short() -> None:
    settings = Settings(database_url=UNREACHABLE, storefront_secret="short")
    app = TestClient(create_app(settings, model=ScriptedChatModel(["Never"])))

    response = app.post("/cases", json={"message": "Hi"}, headers=turn_headers("short"))

    assert response.status_code == 401


def test_a_case_is_opened_answered_continued_and_read_back(database_url: str) -> None:
    app = client(database_url, ["First reply", "Second reply"])

    opened = app.post("/cases", json={"message": "Where is my order?"}, headers=turn_headers())
    assert opened.status_code == 201
    case_id = opened.json()["case_id"]
    assert opened.json()["reply"]["content"] == "First reply"

    sent = app.post(
        f"/cases/{case_id}/messages", json={"message": "Order 1001"}, headers=turn_headers()
    )
    assert sent.status_code == 200
    assert sent.json()["reply"]["content"] == "Second reply"

    read = app.get(f"/cases/{case_id}/messages", headers=turn_headers())
    assert read.status_code == 200
    assert [(m["role"], m["content"]) for m in read.json()["messages"]] == [
        ("shopper", "Where is my order?"),
        ("agent", "First reply"),
        ("shopper", "Order 1001"),
        ("agent", "Second reply"),
    ]


def test_an_unknown_case_is_not_found(database_url: str) -> None:
    app = client(database_url)

    sent = app.post(f"/cases/{uuid4()}/messages", json={"message": "Hi"}, headers=turn_headers())
    read = app.get(f"/cases/{uuid4()}/messages", headers=turn_headers())

    assert (sent.status_code, read.status_code) == (404, 404)


def test_a_turn_needs_a_correlation_id(database_url: str) -> None:
    response = client(database_url).post(
        "/cases", json={"message": "Hi"}, headers={"authorization": f"Bearer {SECRET}"}
    )

    assert response.status_code == 422


def failing(database_url: str) -> TestClient:
    """A client whose model has no reply to give, so every turn fails."""
    settings = Settings(database_url=database_url, storefront_secret=SECRET)
    return TestClient(create_app(settings, model=ScriptedChatModel([])))


def test_a_failed_first_message_is_answered_with_an_apology_and_handed_off(
    database_url: str,
) -> None:
    failed = failing(database_url).post(
        "/cases", json={"message": "Where is my order?"}, headers=turn_headers()
    )

    assert failed.status_code == 201
    assert failed.json()["reply"]["content"] == AGENT_FAILURE_REPLY
    assert failed.json()["status"] == "handed_off"


def test_the_handoff_endpoint_hands_the_case_off_without_a_model_call(database_url: str) -> None:
    # One scripted reply: a second model call would fail the turn instead.
    settings = Settings(database_url=database_url, storefront_secret=SECRET)
    app = TestClient(create_app(settings, model=ScriptedChatModel(["How can I help?"])))
    case_id = app.post("/cases", json={"message": "Hi"}, headers=turn_headers()).json()["case_id"]

    handed_off = app.post(f"/cases/{case_id}/handoff", headers=turn_headers())

    assert handed_off.status_code == 200
    assert handed_off.json()["reply"]["content"] == HANDOFF_REPLY
    assert handed_off.json()["status"] == "handed_off"
    read = app.get(f"/cases/{case_id}/messages", headers=turn_headers())
    assert read.json()["status"] == "handed_off"
    assert read.json()["messages"][-1]["content"] == HANDOFF_REPLY


def test_the_handoff_endpoint_refuses_an_unknown_case(database_url: str) -> None:
    response = client(database_url).post(f"/cases/{uuid4()}/handoff", headers=turn_headers())

    assert response.status_code == 404


def test_a_message_on_a_handed_off_case_is_gone_so_the_storefront_opens_a_new_one(
    database_url: str,
) -> None:
    app = client(database_url)
    case_id = app.post("/cases", json={"message": "Hi"}, headers=turn_headers()).json()["case_id"]
    app.post(f"/cases/{case_id}/handoff", headers=turn_headers())

    sent = app.post(
        f"/cases/{case_id}/messages", json={"message": "One more thing"}, headers=turn_headers()
    )

    assert sent.status_code == 410
    read = app.get(f"/cases/{case_id}/messages", headers=turn_headers())
    assert len(read.json()["messages"]) == 3


async def test_the_handoffs_command_lists_handed_off_cases_with_reason_and_priority(
    database_url: str,
) -> None:
    app = client(database_url)
    handed_off = app.post("/cases", json={"message": "Hi"}, headers=turn_headers()).json()
    app.post("/cases", json={"message": "Still open"}, headers=turn_headers())
    app.post(f"/cases/{handed_off['case_id']}/handoff", headers=turn_headers())

    listed = (await handoffs(database_url)).splitlines()

    assert listed[0].split("\t") == [
        "priority",
        "reason",
        "complaint",
        "handed_off_at",
        "case_id",
    ]
    [row] = listed[1:]
    priority, reason, complaint, _, case_id = row.split("\t")
    assert (priority, reason, complaint, case_id) == (
        "P3",
        "wants_human",
        "no",
        handed_off["case_id"],
    )


async def test_a_second_message_while_the_agent_answers_is_refused_as_still_answering(
    database_url: str,
) -> None:
    settings = Settings(database_url=database_url, storefront_secret=SECRET)
    model = ScriptedChatModel(["Scripted reply"], repeat=True, delay_seconds=0.5)
    transport = httpx.ASGITransport(app=create_app(settings, model=model))
    async with httpx.AsyncClient(transport=transport, base_url="http://agent") as http:
        opened = await http.post("/cases", json={"message": "Hi"}, headers=turn_headers())
        path = f"/cases/{opened.json()['case_id']}/messages"
        running = asyncio.create_task(
            http.post(path, json={"message": "Order 1042"}, headers=turn_headers())
        )
        async with asyncio.timeout(5):
            while (await http.get(path, headers=turn_headers())).json()["status"] == "open":
                await asyncio.sleep(0.01)

        refused = await http.post(path, json={"message": "Hello?"}, headers=turn_headers())

        assert (refused.status_code, refused.json()) == (409, {"detail": "still answering"})
        assert (await running).status_code == 200
        stored = (await http.get(path, headers=turn_headers())).json()["messages"]
        assert "Hello?" not in [m["content"] for m in stored]


def test_the_service_leaves_retrying_a_model_call_to_the_proxy(database_url: str) -> None:
    settings = Settings(database_url=database_url, storefront_secret=SECRET)
    model = ScriptedChatModel([ScriptedModelError("down"), "Never sent."], record=True)
    http = TestClient(create_app(settings, model=model))

    opened = http.post("/cases", json={"message": "Hi"}, headers=turn_headers())

    assert opened.json()["status"] == "handed_off"
    assert len(model.calls) == 1
