#!/usr/bin/env bash
# Fails on a Python `noqa` or `type: ignore` that doesn't say why it's right
# (.factory/CODING_STANDARDS.md). Ruff's PGH rules already refuse the blanket
# forms; this refuses a specific code with no reason after it:
#
#   x = f(url)  # noqa: S310 - the URL is the proxy's, from the env
#   y: T = row[0]  # type: ignore[assignment]  # the table's CHECK holds it to T
#
# A `type: ignore` takes its reason as a second comment: mypy rejects any
# other text after the brackets.
#
#   scripts/check-suppression-reasons.sh [path...]   # default: every tracked .py
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

# The forms ruff honours: `noqa` in any case, a file's `ruff: noqa` or
# `flake8: noqa`, spaces around the colons, and codes split by commas or
# spaces. Atomic groups, so a code can't backtrack to a shorter one and pass.
code='[A-Z]+[0-9]+'
noqa='#[ \t]*(?:(?:ruff|flake8)[ \t]*:[ \t]*)?(?i:noqa)[ \t]*:'
noqa+='(?>[ \t]*'$code'(?:(?:[ \t]*,[ \t]*|[ \t]+)'$code')*)(?![ \t]+-[ \t]+\S)'
type_ignore='#[ \t]*type:[ \t]*ignore\[[^\]]*\](?![ \t]*#[ \t]*\S)'

if (($#)); then
  paths=("$@")
else
  paths=('*.py' '*.pyi')
fi

if git grep --untracked -nP -e "$noqa" -e "$type_ignore" -- "${paths[@]}"; then
  printf '\nA noqa or type: ignore above has no reason: add " - why" after a noqa code, "  # why" after a type: ignore.\n' >&2
  exit 1
fi
