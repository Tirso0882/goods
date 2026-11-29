"""The core stays reusable: it imports nothing from the web shell or Medusa (ADR 0019).

It knows only the commerce port's vocabulary, and the port can only read.
"""

import ast
import re
from pathlib import Path

import agent_core
from agent_core.tools import TOOLS

# The service shell, the web stack it is built on, and the store platform.
FORBIDDEN = {"agent_service", "fastapi", "starlette", "uvicorn", "medusa", "medusajs"}
SOURCE = Path(agent_core.__file__).parent


def imported_modules(path: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(), filename=str(path))):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            modules.add(node.module.split(".")[0])
    return modules


def test_the_core_imports_nothing_from_the_service_shell() -> None:
    offenders = {
        str(path.relative_to(SOURCE)): sorted(imported_modules(path) & FORBIDDEN)
        for path in sorted(SOURCE.rglob("*.py"))
        if imported_modules(path) & FORBIDDEN
    }

    assert offenders == {}


# Words of the store platform, and the prefixes of its IDs, such as `order_01...`.
PLATFORM_WORDS = re.compile(r"medusa|\b(order|cus|prod|variant|fulfillment)_01", re.IGNORECASE)


def names_and_strings(path: Path) -> list[str]:
    """Every identifier and every string in the code, docstrings left out."""
    tree = ast.parse(path.read_text(), filename=str(path))
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
    }
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            found.append(node.id)
        elif isinstance(node, ast.Attribute):
            found.append(node.attr)
        elif isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            found.append(node.name)
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docstrings
        ):
            found.append(node.value)
    return found


def test_the_core_names_no_store_platform_type_or_id() -> None:
    offenders = {
        str(path.relative_to(SOURCE)): hits
        for path in sorted(SOURCE.rglob("*.py"))
        if (hits := [n for n in names_and_strings(path) if PLATFORM_WORDS.search(n)])
    }

    assert offenders == {}


def test_the_agent_has_only_the_two_read_tools_and_the_handoff() -> None:
    # None can change anything in the store: the port has no write operation,
    # and the handoff writes only to the agent database.
    assert sorted(tool.name for tool in TOOLS) == [
        "get_order",
        "hand_off_to_human",
        "verify_shopper",
    ]
