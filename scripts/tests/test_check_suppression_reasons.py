"""The reason check: every noqa and type: ignore says why it is right.

Ruff can find a blanket one but not one with codes and no reason. The reason
follows a noqa as ` - reason`, and a type: ignore as `  # reason`, since mypy
rejects anything else after the codes.
"""

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).parents[1] / "check_suppression_reasons.py"


def load_check() -> ModuleType:
    # A script run from verify.sh and CI, not a package: load it from its path.
    spec = importlib.util.spec_from_file_location("check_suppression_reasons", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check = load_check()


def problems_in(tmp_path: Path, source: str) -> list[str]:
    path = tmp_path / "example.py"
    path.write_text(source)
    problems: list[str] = check.problems([path])
    return problems


@pytest.mark.parametrize(
    "source",
    [
        "total = 1  # noqa: S101\n",
        "total = 1  # noqa: S101, S105\n",
        "total = 1  # noqa:S101 -\n",
        "total: int = '1'  # type: ignore[assignment]\n",
        "total: int = '1'  # type: ignore[assignment, misc]  #\n",
    ],
    ids=["noqa", "noqa with two codes", "noqa with an empty reason", "type ignore", "empty #"],
)
def test_a_suppression_with_no_reason_is_a_problem(tmp_path: Path, source: str) -> None:
    problems = problems_in(tmp_path, source)

    assert len(problems) == 1
    assert problems[0].startswith(f"{tmp_path / 'example.py'}:1: no reason after")


@pytest.mark.parametrize(
    "source",
    [
        "total = 1  # noqa: S101 - the settings require it\n",
        "total = 1  # noqa: S101, S105 - a placeholder, not a secret\n",
        "total: int = '1'  # type: ignore[assignment]  # the table's CHECK holds it\n",
        "total = 1\n# A noqa: S101 tells ruff to skip a line.\n",
    ],
    ids=["noqa", "noqa with two codes", "type ignore", "words about noqa"],
)
def test_a_suppression_with_a_reason_passes(tmp_path: Path, source: str) -> None:
    problems = problems_in(tmp_path, source)

    assert problems == []


def test_a_suppression_in_a_string_is_not_a_comment(tmp_path: Path) -> None:
    problems = problems_in(tmp_path, 'example = "total = 1  # noqa: S101"\n')

    assert problems == []


def test_the_check_fails_on_a_suppression_with_no_reason(tmp_path: Path) -> None:
    path = tmp_path / "example.py"
    path.write_text("total = 1\nport = 1  # noqa: S104\n")

    result = subprocess.run(  # noqa: S603 - a fixed command on a file of the test's own
        [sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True, check=False
    )

    assert result.returncode == 1
    assert f"{path}:2: no reason after" in result.stdout


def test_the_repo_has_no_suppression_without_a_reason() -> None:
    result = subprocess.run(  # noqa: S603 - a fixed command, with no input in its arguments
        [sys.executable, str(SCRIPT)], capture_output=True, text=True, check=False
    )

    assert (result.returncode, result.stdout) == (0, "")
