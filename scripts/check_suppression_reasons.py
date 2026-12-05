"""Fails on a noqa or type: ignore that doesn't say why it is right.

The coding standards allow either only with a reason. Ruff finds a blanket one
(PGH) but can't require the reason, so this does:

    port = 1  # noqa: S104 - the container's port, published by compose
    status: CaseStatus = row[0]  # type: ignore[assignment]  # the CHECK holds it

A noqa takes ` - reason`. A type: ignore takes `  # reason`: mypy rejects
anything else after its codes.

    python scripts/check_suppression_reasons.py [FILE ...]

With no files, it checks every Python file git tracks.
"""

import os
import re
import subprocess
import sys
import tokenize
from collections.abc import Iterable
from pathlib import Path

# The directive, with its codes if it has any, then what follows it.
NOQA = re.compile(
    r"(?P<directive>#\s*noqa\b(?::\s*[A-Z]+[0-9]+(?:[\s,]+[A-Z]+[0-9]+)*)?)(?P<rest>.*)", re.I
)
TYPE_IGNORE = re.compile(r"(?P<directive>#\s*type:\s*ignore\b(?:\[[^\]]*\])?)(?P<rest>.*)")
NOQA_REASON = re.compile(r"\s+-\s+\S")
TYPE_IGNORE_REASON = re.compile(r"\s*#\s*\S")


def problems(paths: Iterable[Path]) -> list[str]:
    """One line per suppression with no reason, as `path:line: ...`."""
    found: list[str] = []
    for path in paths:
        with tokenize.open(path) as source:
            for token in tokenize.generate_tokens(source.readline):
                if token.type != tokenize.COMMENT:
                    continue
                problem = _problem(token.string)
                if problem:
                    found.append(f"{path}:{token.start[0]}: {problem}")
    return found


def _problem(comment: str) -> str | None:
    noqa = NOQA.search(comment)
    if noqa and not NOQA_REASON.match(noqa["rest"]):
        return f'no reason after "{noqa["directive"]}": add " - reason"'
    ignore = TYPE_IGNORE.search(comment)
    if ignore and not TYPE_IGNORE_REASON.match(ignore["rest"]):
        return f'no reason after "{ignore["directive"]}": add "  # reason"'
    return None


def tracked_python_files() -> list[Path]:
    """Every Python file git tracks, from the root of the repo."""
    root = Path(__file__).resolve().parents[1]
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.py", "*.pyi"],  # noqa: S607 - git from the PATH, as verify.sh runs it
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [Path(os.path.relpath(root / name)) for name in listed.split("\0") if name]


def main(arguments: list[str]) -> int:
    found = problems([Path(name) for name in arguments] or tracked_python_files())
    for problem in found:
        print(problem)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
