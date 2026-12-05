#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
SUITE="${1:-all}"

if [[ -n "${PYTHON:-}" ]]; then
  TEST_PYTHON="$PYTHON"
elif [[ -x "$ROOT/.venv/bin/python" ]]; then
  TEST_PYTHON="$ROOT/.venv/bin/python"
else
  TEST_PYTHON="python3"
fi

cd "$ROOT"

run_node_unit() {
  node --test tests/unit/node/*.test.mjs
}

case "$SUITE" in
  unit)
    "$TEST_PYTHON" -m pytest tests/unit
    run_node_unit
    ;;
  integration)
    "$TEST_PYTHON" -m pytest tests/integration -m "not sdk"
    ;;
  sdk)
    SDK_PYTHON="${OPENHANDS_SDK_PYTHON:-runtime/openhands-native/venv/bin/python}"
    if [[ ! -x "$SDK_PYTHON" ]]; then
      echo "Set OPENHANDS_SDK_PYTHON to a Python environment with requirements-sdk-test.txt installed." >&2
      exit 2
    fi
    "$SDK_PYTHON" -m pytest tests/integration/sdk
    ;;
  smoke)
    "$TEST_PYTHON" -m pytest tests/smoke
    ;;
  system)
    "$TEST_PYTHON" -m pytest tests/system
    ;;
  coverage)
    "$TEST_PYTHON" -m pytest tests -m "not sdk" --cov --cov-report=term-missing --cov-report=xml
    run_node_unit
    ;;
  all)
    "$TEST_PYTHON" -m pytest tests -m "not sdk"
    run_node_unit
    ;;
  *)
    echo "Usage: $0 [unit|integration|sdk|smoke|system|coverage|all]" >&2
    exit 2
    ;;
esac
