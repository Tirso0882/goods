"""Masking: what a trace may carry once it leaves the stack.

No email, name, street address, postcode or phone number, and no secret or
verification grant (docs/design.md#personal-data). Order numbers, case IDs,
correlation IDs and tool names stay, so a trace can still be followed.
"""

import json
from uuid import uuid4

import pytest

from agent_core.masking import mask

GRANT = "Zk3q9V_x-2mB7cP4nR8sT1uW6yA0dE5fG3hJ9kL2"


@pytest.mark.parametrize(
    "email",
    ["anna@example.test", "Anna.Kowalska+orders@Example.CO.uk", "jan_nowak@poczta.example.pl"],
)
def test_an_email_address_is_masked(email: str) -> None:
    masked = mask(f"My email is {email}, thanks")

    assert email not in masked
    assert masked.startswith("My email is ")


@pytest.mark.parametrize(
    "postcode", ["00-950", "00950", "31-042", "SW1A 1AA", "EC1A 1BB", "10115", "90210"]
)
def test_a_postcode_is_masked(postcode: str) -> None:
    masked = mask(f"Order 1042, postcode {postcode}.")

    assert postcode not in masked
    assert "1042" in masked


@pytest.mark.parametrize(
    "phone",
    [
        "+48 600 700 800",
        "+48600700800",
        "+48 22 123 45 67",
        "0048 600-700-800",
        "600 700 800",
        "600-700-800",
        "(22) 123 45 67",
        "+44 20 7946 0958",
        "+1 (415) 555-2671",
    ],
)
def test_a_phone_number_is_masked(phone: str) -> None:
    masked = mask(f"Call me on {phone} please")

    assert phone not in masked
    assert not any(part in masked for part in ("600", "700 800", "7946", "555-2671", "123 45"))


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("Hi, my name is Anna Kowalska and I ordered a ring", "Anna Kowalska"),
        ("Hello, I'm John Smith.", "John Smith"),
        ("Dzień dobry, nazywam się Łukasz Żółkiewski.", "Łukasz Żółkiewski"),
        ("Mam na imię Zofia, zamówiłam pierścionek", "Zofia"),
        ("Jestem Małgorzata Wiśniewska, gdzie moja paczka?", "Małgorzata Wiśniewska"),
        ("Where is it? Regards, Peter Brown", "Peter Brown"),
        ("Gdzie paczka? Pozdrawiam, Kasia", "Kasia"),
        ("Please ask Mrs Jones to call", "Jones"),
        ("Proszę przekazać to Pani Nowak", "Nowak"),
    ],
)
def test_a_name_is_masked(text: str, name: str) -> None:
    masked = mask(text)

    for part in name.split():
        assert part not in masked


@pytest.mark.parametrize(
    "address",
    [
        "ul. Marszałkowska 10/12",
        "ulica Długa 5",
        "al. Jerozolimskie 123A",
        "Aleje Ujazdowskie 1/3",
        "os. Kościuszkowskie 4 m. 7",
        "pl. Zbawiciela 2",
        "Marszałkowska 10/12",
        "221B Baker Street",
        "10 Downing St",
        "1600 Pennsylvania Avenue",
    ],
)
def test_a_street_address_is_masked(address: str) -> None:
    masked = mask(f"Please ship to {address}, Warszawa")

    assert address not in masked
    assert not any(word in masked for word in address.split() if len(word) > 3)


def test_a_verification_grant_in_text_is_masked() -> None:
    masked = mask(f"x-verification-grant: {GRANT}")

    assert GRANT not in masked


@pytest.mark.parametrize(
    "secret",
    [
        "Bearer storefront-secret-0123456789abcdef",
        "sk-lf-1234abcd-5678-efgh",
        "sk-agent-0123456789abcdef",
        "pk-lf-1234abcd-5678-efgh",
    ],
)
def test_a_secret_in_text_is_masked(secret: str) -> None:
    masked = mask(f"authorization {secret}")

    assert secret.split()[-1] not in masked


@pytest.mark.parametrize(
    "key",
    [
        "grant",
        "x-verification-grant",
        "authorization",
        "secret",
        "support_secret",
        "api_key",
        "password",
        "access_token",
    ],
)
def test_a_value_under_a_secret_key_is_masked(key: str) -> None:
    masked = mask({key: "short", "nested": [{key: "also short"}]})

    assert "short" not in json.dumps(masked)


@pytest.mark.parametrize(
    "key",
    ["email", "postcode", "postal_code", "phone", "first_name", "last_name", "name", "address_1"],
)
def test_a_value_under_a_personal_data_key_is_masked(key: str) -> None:
    masked = mask({key: "anything at all"})

    assert "anything at all" not in json.dumps(masked)


@pytest.mark.parametrize(
    ("key", "number"), [("postcode", 10115), ("phone", 600700800), ("password", 1234)]
)
def test_a_number_under_a_personal_data_or_secret_key_is_masked(key: str, number: int) -> None:
    masked = mask({key: number})

    assert str(number) not in json.dumps(masked)


def test_a_tool_call_keeps_its_tool_name() -> None:
    call = {"name": "verify_shopper", "args": {"order_number": "1042"}, "type": "tool_call"}

    assert mask(call) == call


def test_a_name_that_is_not_a_tool_name_is_masked() -> None:
    masked = mask({"name": "anna_kowalska Anna"})

    assert "anna" not in json.dumps(masked).lower()


def test_tool_arguments_keep_the_order_number_and_lose_the_proof() -> None:
    arguments = {"email": "Anna@Example.test", "order_number": "1042", "postcode": "00950"}

    masked = mask(arguments)

    assert masked["order_number"] == "1042"
    assert "Anna@Example.test" not in json.dumps(masked)
    assert "00950" not in json.dumps(masked)


def test_personal_data_inside_a_json_string_is_masked() -> None:
    # A tool result reaches the model as JSON text inside a message.
    content = json.dumps({"type": "tool_result", "data": {"note": "Ring for anna@example.test"}})

    masked = mask({"role": "tool", "content": content})

    assert "anna@example.test" not in json.dumps(masked)
    assert json.loads(masked["content"])["type"] == "tool_result"


def test_what_follows_a_trace_stays() -> None:
    case_id, correlation_id = str(uuid4()), str(uuid4())
    order = {
        "order_number": "1042",
        "placed_at": "2026-11-01T10:00:00Z",
        "status": "shipped",
        "after_sale": "none",
        "items": [{"title": "Silver ring", "variant": "Size 14", "sku": "RING-14", "quantity": 1}],
        "shipping_method": "InPost courier",
        "tracking": [{"number": "620123456789012345678901", "url": None}],
    }
    data = {
        "case_id": case_id,
        "correlation_id": correlation_id,
        "tool": "get_order",
        "order": order,
        "usage": {"input_tokens": 1200, "output_tokens": 80},
    }

    assert mask(data) == data


def test_an_order_status_reply_keeps_its_facts() -> None:
    reply = (
        "Your order 1042 placed on 2026-11-01 has shipped with InPost courier. "
        "Tracking number: 620123456789012345678901. Items: Silver ring (Size 14), 1 pc."
    )

    assert mask(reply) == reply


def test_masking_twice_changes_nothing_more() -> None:
    text = "I'm Anna Kowalska, anna@example.test, +48 600 700 800, ul. Długa 5, 00-950 Warszawa"

    once = mask(text)

    assert mask(once) == once
