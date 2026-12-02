#!/usr/bin/env bash
# Checks that ruff and scripts/check-suppression-reasons.sh refuse each Python
# pattern .factory/CODING_STANDARDS.md bans, and pass the forms it allows.
#
# Ruff reads each snippet from stdin under a path in the repo, so it applies
# that path's config: the workspace's, or agent-core's on top of it. The
# reason check runs in a throwaway git repo, since it greps the repo it is in.
#
#   scripts/python-standards.test.sh
#
# Needs uv. Run from anywhere.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/.." && pwd)
CORE=packages/agent-core/src/agent_core/probe.py
SERVICE=apps/agent/src/agent_service/probe.py

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
git -C "$TMP" init -q

failures=0
fail() { echo "FAIL: $*" >&2; failures=$((failures + 1)); }
pass() { echo "ok: $*"; }

# ruff_output <path> <source>: ruff's findings for the source, as if at path.
ruff_output() {
  (cd "$ROOT" && printf '%s\n' "$2" |
    uv run -q ruff check --no-cache --output-format concise --stdin-filename "$1" - || true)
}

# refuses <rule> <path> <source>: ruff reports the rule for the source.
refuses() {
  if ruff_output "$2" "$3" | grep -q ": $1 "; then
    pass "ruff refuses $1 in $2: $3"
  else
    fail "ruff lets through, in $2: $3 (expected $1)"
  fi
}

# allows <rule> <path> <source>: ruff doesn't report the rule for the source.
allows() {
  if ruff_output "$2" "$3" | grep -q ": $1 "; then
    fail "ruff refuses, in $2: $3 (expected no $1)"
  else
    pass "ruff allows in $2: $3"
  fi
}

# reasons <expected exit> <source>: the reason check's verdict on the source.
reasons() {
  printf '%s\n' "$2" >"$TMP/probe.py"
  local status=0
  (cd "$TMP" && "$HERE/check-suppression-reasons.sh" probe.py) >/dev/null 2>&1 || status=$?
  if [[ $status == "$1" ]]; then
    pass "the reason check exits $1 on: $2"
  else
    fail "the reason check exits $status, not $1, on: $2"
  fi
}

DOC='"""A probe."""'

refuses D100 "$SERVICE" 'x = 1'
refuses D104 apps/agent/src/agent_service/probe/__init__.py 'x = 1'
refuses ERA001 "$SERVICE" "$DOC
# x = compute(1, 2)"
refuses TD003 "$SERVICE" "$DOC
# TODO: the refund path"
allows TD003 "$SERVICE" "$DOC
# TODO: the refund path, left for the policy work (#123)"
refuses PGH003 "$SERVICE" "$DOC
x: int = 1  # type: ignore"
refuses PGH004 "$SERVICE" "$DOC
x = 1  # noqa"

for module in "import openai" "from anthropic import Anthropic" "from unittest.mock import patch"; do
  refuses TID251 "$SERVICE" "$DOC
$module"
  refuses TID251 "$CORE" "$DOC
$module"
done
for module in "from fastapi import FastAPI" "from os import environ"; do
  refuses TID251 "$CORE" "$DOC
$module"
  allows TID251 "$SERVICE" "$DOC
$module"
done
refuses TID251 "$CORE" "$DOC
import os

x = os.environ.get('A')"

reasons 1 'x = f(url)  # noqa: S310'
reasons 1 'x = f(url)  # noqa:S310,S104'
reasons 1 'x = f(url)  # noqa: S310 E501'
reasons 1 'x = f(url)  # NOQA: S310'
reasons 1 'x = f(url)  # noqa: S310 -'
reasons 1 'x = f(url)  # noqa : S310'
reasons 1 '# ruff: noqa: E501'
reasons 1 '# flake8: noqa: E501'
reasons 1 'y: T = row[0]  # type: ignore[assignment]'
reasons 0 'x = f(url)  # noqa: S310 - the URL is the proxy'"'"'s'
reasons 0 'x = f(url)  # noqa: S310, S104 - the proxy, inside the container'
reasons 0 'x = f(url)  # noqa: S310 E501 - the proxy'"'"'s long URL'
reasons 0 '# ruff: noqa: E501 - the fixtures hold long URLs'
reasons 0 'y: T = row[0]  # type: ignore[assignment]  # the CHECK holds it to T'

if ((failures)); then
  echo "$failures failed" >&2
  exit 1
fi
