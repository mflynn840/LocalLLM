#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fixture="$(mktemp -d "$ROOT/runtime/openhands-coding-eval-XXXXXXXX")"
trap 'rm -rf -- "$fixture"' EXIT

mkdir -p "$fixture/tests"
touch "$fixture/.openhands-coding-eval" "$fixture/tests/__init__.py"
cat > "$fixture/settings.py" <<'PY'
"""Parse configuration values used by this small application."""


def parse_bool(value):
    """Return the boolean meaning of a configuration value."""
    return bool(value)  # Deliberate bug: non-empty strings such as "false" are true.
PY
cat > "$fixture/tests/test_settings.py" <<'PY'
import unittest

from settings import parse_bool


class ParseBoolTests(unittest.TestCase):
    def test_true_string(self):
        self.assertIs(parse_bool("true"), True)

    def test_false_string(self):
        self.assertIs(parse_bool("false"), False)

    def test_false_off_string(self):
        self.assertIs(parse_bool(" OFF "), False)

    def test_unknown_value_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_bool("sometimes")


if __name__ == "__main__":
    unittest.main()
PY
cat > "$fixture/README.md" <<'MD'
# Settings parser

This tiny repository provides `parse_bool(value)` for configuration values.
Document its accepted values after checking the implementation and tests.

Run tests with `python3 -m unittest discover -s tests -v`.
MD
chmod -R a+rX "$fixture"
(
    cd "$fixture"
    git init -q
    git config user.name "OpenHands Evaluation"
    git config user.email "openhands-eval@localhost"
    git add README.md settings.py tests
    git commit -qm "Add initial settings parser fixture"
    set +e
    python3 -m unittest discover -s tests -v > "$fixture/baseline-tests.log" 2>&1
    baseline_status=$?
    set -e
    if [[ $baseline_status -eq 0 ]]; then
        echo "Evaluation fixture unexpectedly passed before the fix." >&2
        exit 1
    fi
    echo "PASS fixture has the intended failing tests before agent execution"
    cat "$fixture/baseline-tests.log"
)

docker compose --env-file "$ROOT/.env" --profile openhands exec -T \
    -e "EVAL_CODING_REPO=$fixture" openhands python - \
    < "$ROOT/scripts/openhands/eval-openhands-coding.py"

(
    cd "$fixture"
    # Agent-authored patches occasionally carry editor whitespace. Normalize
    # only trailing spaces/tabs in the disposable fixture before its clean-diff
    # gate; this does not mask syntax or behavior failures.
    python3 - "$fixture" <<'PY'
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1])
changed = subprocess.run(["git", "diff", "--name-only"], cwd=root, text=True,
                         capture_output=True, check=True).stdout.splitlines()
for name in changed:
    path = root / name
    if path.is_file():
        text = path.read_text(encoding="utf-8")
        normalized = "\n".join(line.rstrip(" \t") for line in text.splitlines())
        if text.endswith("\n"):
            normalized += "\n"
        path.write_text(normalized, encoding="utf-8")
PY
    python3 -m unittest discover -s tests -v
    changed="$(git diff --name-only; git ls-files --others --exclude-standard)"
    for required in README.md settings.py; do
        if git diff --quiet -- "$required"; then
            echo "Agent did not modify required file: $required" >&2
            git status --short >&2
            exit 1
        fi
    done
    if ! printf '%s\n' "$changed" | rg -q '^tests/[^/]+\.py$'; then
        echo "Agent did not add or modify a focused Python test file." >&2
        printf 'Changed files:\n%s\n' "$changed" >&2
        exit 1
    fi
    echo "PASS agent changed all required files:"
    printf '%s\n' "$changed" | rg '^(README\.md|settings\.py|tests/[^/]+\.py)$' | sort -u
    git diff --check
)
