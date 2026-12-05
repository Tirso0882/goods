"""The coding standards' Python rules that ruff enforces, from the repo's own config.

Each case lints a snippet as if it were a file at the given path, so the root
pyproject.toml and agent-core's own ruff config both apply as they do in CI.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
CORE_MODULE = "packages/agent-core/src/agent_core/example.py"
SERVICE_MODULE = "apps/agent/src/agent_service/example.py"
EVALS_MODULE = "evals/src/evals/example.py"
DOCSTRING = '"""An example module."""\n\n'


def ruff_codes(path: str, source: str) -> set[str]:
    # The ruff of the dev group, run on a fixed command with the snippet on stdin.
    result = subprocess.run(  # noqa: S603 - a fixed command, with no input in its arguments
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "--no-cache",
            "--output-format=json",
            "--stdin-filename",
            path,
            "-",
        ],
        input=source,
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    )
    return {finding["code"] for finding in json.loads(result.stdout)}


@pytest.mark.parametrize(
    ("source", "code"),
    [
        (DOCSTRING + "total = 1\n# total = 2\n", "ERA001"),
        (DOCSTRING + "# TODO(shop): count the returns\ntotal = 1\n", "TD003"),
        (DOCSTRING + "total: int = 1  # type: ignore\n", "PGH003"),
        (DOCSTRING + "total = 1  # noqa\n", "PGH004"),
        ("total = 1\n", "D100"),
        (DOCSTRING + "import openai\n", "TID251"),
        (DOCSTRING + "from anthropic import Anthropic\n", "TID251"),
        (DOCSTRING + "from unittest.mock import Mock\n", "TID251"),
    ],
    ids=[
        "commented-out code",
        "a todo with no issue",
        "a blanket type ignore",
        "a blanket noqa",
        "a module with no docstring",
        "the openai client",
        "the anthropic client",
        "unittest.mock",
    ],
)
@pytest.mark.parametrize("path", [CORE_MODULE, SERVICE_MODULE, EVALS_MODULE])
def test_ruff_finds_each_python_rule_of_the_coding_standards(
    path: str, source: str, code: str
) -> None:
    codes = ruff_codes(path, source)

    assert code in codes


def test_ruff_finds_a_package_with_no_docstring() -> None:
    codes = ruff_codes("packages/agent-core/src/agent_core/example/__init__.py", "total = 1\n")

    assert "D104" in codes


def test_a_todo_that_links_its_issue_passes() -> None:
    source = DOCSTRING + "# TODO(shop): count the returns (#247)\ntotal = 1\n"

    codes = ruff_codes(CORE_MODULE, source)

    assert codes == set()


@pytest.mark.parametrize(
    "source",
    [
        "from fastapi import FastAPI\n",
        "import os\n\nport = os.environ['PORT']\n",
    ],
    ids=["fastapi", "os.environ"],
)
def test_ruff_keeps_the_web_shell_and_the_environment_out_of_the_core(source: str) -> None:
    core_codes = ruff_codes(CORE_MODULE, DOCSTRING + source)
    service_codes = ruff_codes(SERVICE_MODULE, DOCSTRING + source)

    assert "TID251" in core_codes
    assert "TID251" not in service_codes
