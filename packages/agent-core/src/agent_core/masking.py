"""Masking: personal data and secrets out of anything a trace carries.

A trace leaves the stack for Langfuse, a processor (docs/design.md#personal-data).
Before it does, every value it holds goes through `mask`: no email, name, street
address, postcode or phone number, and no secret or verification grant. Order
numbers, case IDs, correlation IDs and tool names stay, so a turn can still be
followed through its trace.

Two layers. A value under a key that names personal data or a secret is masked
whole, whatever it looks like. Any other text is searched for what personal data
and secrets look like, in Polish and English formats. The patterns lean towards
masking: a phone-like or postcode-like number in free text is masked even when
it was something else, because a trace with too little in it costs less than
one with a shopper's details.
"""

import json
import re
from collections.abc import Callable
from typing import overload

# The placeholders. None of them matches a pattern, so masking twice changes nothing.
EMAIL = "[email]"
PHONE = "[phone]"
POSTCODE = "[postcode]"
NAME = "[name]"
ADDRESS = "[address]"
SECRET = "[secret]"  # noqa: S105 - a placeholder that replaces secrets, not one
MASKED = "[masked]"

# Keys whose value is masked whole. Compared lowercase, with `-` read as `_`.
_PERSONAL_KEYS = frozenset(
    {
        "email",
        "postcode",
        "postal_code",
        "zip",
        "zip_code",
        "phone",
        "phone_number",
        "name",
        "first_name",
        "last_name",
        "full_name",
        "address",
        "address_1",
        "address_2",
        "street",
        "shipping_address",
        "billing_address",
    }
)
_SECRET_KEYS = frozenset(
    {
        "authorization",
        "api_key",
        "apikey",
        "password",
        "token",
        "access_token",
        "refresh_token",
        "public_key",
        "secret_key",
    }
)
# Kept as they are: the facts a trace is followed by, never personal data.
_KEPT_KEYS = frozenset({"order_number", "case_id", "correlation_id", "tool"})
# A tool's name, such as `verify_shopper`, under a `name` key in a tool call.
# No person's name is written in snake case, so it stays.
_TOOL_NAME = re.compile(r"[a-z]+(?:_[a-z]+)+")


def _is_secret_key(key: str) -> bool:
    return key in _SECRET_KEYS or "secret" in key or "grant" in key or "password" in key


def _masked_key(key: str) -> str | None:
    """The placeholder for a value under this key, or None to look at the value."""
    normalized = key.lower().replace("-", "_")
    if normalized in _PERSONAL_KEYS:
        return MASKED
    if _is_secret_key(normalized):
        return SECRET
    return None


# Letters, Polish ones included, for names and street names.
_UPPER = "A-ZĄĆĘŁŃÓŚŹŻÀ-ÖØ-Þ"
_LOWER = "a-ząćęłńóśźżß-öø-ÿ"
_CAPITALISED = rf"[{_UPPER}][{_LOWER}]+(?:-[{_UPPER}][{_LOWER}]+)?"
_NAME = rf"{_CAPITALISED}(?:\s+{_CAPITALISED}){{0,2}}"

_UUID = re.compile(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}")

_Rule = tuple[re.Pattern[str], Callable[[re.Match[str]], str]]


def _replace(placeholder: str) -> Callable[[re.Match[str]], str]:
    return lambda _: placeholder


def _keep_group_1(placeholder: str) -> Callable[[re.Match[str]], str]:
    """Keeps the words that introduce the data, masks the data."""
    return lambda match: f"{match.group(1)}{placeholder}"


def _token(match: re.Match[str]) -> str:
    # A UUID is a case or correlation ID: it stays.
    return match.group(0) if _UUID.fullmatch(match.group(0)) else SECRET


def _phone(match: re.Match[str]) -> str:
    digits = sum(character.isdigit() for character in match.group(0))
    international = match.group(0).startswith(("+", "00"))
    if (international and 9 <= digits <= 15) or (not international and digits == 9):
        return PHONE
    return match.group(0)


_RULES: list[_Rule] = [
    # Secrets first, so no later rule takes a piece of one.
    (re.compile(r"(?i)(bearer\s+)\S+"), _keep_group_1(SECRET)),
    (re.compile(r"(?<![\w-])(?:sk|pk)-[A-Za-z0-9_-]{8,}"), _replace(SECRET)),
    # An opaque token such as a verification grant: 32 or more URL-safe characters.
    (re.compile(r"(?<![\w-])[A-Za-z0-9_-]{32,}(?![\w-])"), _token),
    (re.compile(r"[\w.%+-]+@[\w-]+(?:\.[\w-]+)+"), _replace(EMAIL)),
    # Street addresses. Polish: a street prefix, the street and a number.
    (
        re.compile(
            rf"(?i:\b(?:ul\.|ulica|al\.|aleja|aleje|os\.|osiedle|pl\.|plac)\s*)"
            rf"(?:{_CAPITALISED}|\d+)(?:\s+{_CAPITALISED})*"
            rf"(?:\s+\d+[A-Za-z]?(?:\s*/\s*\d+[A-Za-z]?)?(?:\s+(?i:m\.|lok\.)\s*\d+)?)?"
        ),
        _replace(ADDRESS),
    ),
    # A street and a house and flat number, with no prefix: "Marszałkowska 10/12".
    (
        re.compile(rf"\b{_CAPITALISED}(?:\s+{_CAPITALISED})*\s+\d+[A-Za-z]?\s*/\s*\d+[A-Za-z]?\b"),
        _replace(ADDRESS),
    ),
    # English: a number, the street and its kind: "221B Baker Street".
    (
        re.compile(
            rf"\b\d+[A-Za-z]?\s+(?:{_CAPITALISED}\s+){{1,4}}"
            r"(?i:street|st|road|rd|avenue|ave|lane|ln|drive|dr|boulevard|blvd|way|court|ct"
            r"|place|square|sq|terrace|close|crescent)\b\.?"
        ),
        _replace(ADDRESS),
    ),
    # Phone numbers: international with + or 00, or nine national digits.
    (
        re.compile(r"(?<![\w+-])(?:\+|00)?\(?\d(?:[\s.-]?\(?\)?[\s.-]?\d){6,16}(?![\w-])"),
        _phone,
    ),
    # Postcodes: Polish with or without the dash, UK, and five-digit ones.
    (re.compile(r"(?<![\w-])\d{2}-\d{3}(?![\w-])"), _replace(POSTCODE)),
    (
        re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b"),
        _replace(POSTCODE),
    ),
    (re.compile(r"(?<![\w-])\d{5}(?![\w-])"), _replace(POSTCODE)),
    # Names, after the words that introduce one, in English and Polish.
    (
        re.compile(
            r"((?i:\bmy name is|\bi am|\bi'm|\bthis is|\bname:|\bregards,?|\bthanks,?"
            r"|\bcheers,?|\bsincerely,?|\bnazywam się|\bmam na imię|\bjestem|\bimię:"
            r"|\bpozdrawiam,?|\bz poważaniem,?|\bdziękuję,?)\s+)"
            rf"{_NAME}"
        ),
        _keep_group_1(NAME),
    ),
    (
        re.compile(rf"(\b(?:Mr|Mrs|Ms|Miss|Dr|Pan|Pani|Pana|Panią|Panu)\.?\s+){_NAME}"),
        _keep_group_1(NAME),
    ),
]


def mask_text(text: str) -> str:
    """The text with personal data and secrets replaced by placeholders."""
    stripped = text.strip()
    if stripped[:1] in ("{", "[") and stripped[-1:] in ("}", "]"):
        try:
            parsed = json.loads(stripped)
        except ValueError:
            pass
        else:
            if isinstance(parsed, dict | list):
                return json.dumps(mask(parsed), ensure_ascii=False)
    for pattern, replacement in _RULES:
        text = pattern.sub(replacement, text)
    return text


@overload
def mask(value: str) -> str: ...
@overload
def mask[T](value: T) -> T: ...
def mask(value: object) -> object:
    """The value with personal data and secrets masked, its shape unchanged.

    Dictionaries, lists and tuples are masked item by item, text as `mask_text`.
    Anything else, such as numbers, is returned as it is.
    """
    if isinstance(value, str):
        return mask_text(value)
    if isinstance(value, dict):
        return {key: _mask_item(str(key), item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return type(value)(mask(item) for item in value)
    return value


def _mask_item(key: str, value: object) -> object:
    # No data to mask. A number is masked under a key that names personal data,
    # since a postcode or a phone number can come as one.
    if value is None or isinstance(value, bool):
        return value
    if key == "name" and isinstance(value, str) and _TOOL_NAME.fullmatch(value):
        return value
    placeholder = _masked_key(key)
    if placeholder is not None:
        return placeholder
    if key in _KEPT_KEYS and isinstance(value, str):
        return value
    return mask(value)
