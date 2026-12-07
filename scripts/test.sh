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
  local module_link="$ROOT/services/openhands/node_modules"
  if [[ -e "$module_link" || -L "$module_link" ]]; then
    echo "Refusing to replace existing $module_link; run Node tests with a clean service module path." >&2
    return 2
  fi
  npm ci --prefix "$ROOT/services/openhands/node-test-deps" --ignore-scripts --no-audit --no-fund
  ln -s "$ROOT/services/openhands/node-test-deps/node_modules" "$module_link"
  trap 'if [[ -L "$ROOT/services/openhands/node_modules" ]]; then unlink "$ROOT/services/openhands/node_modules"; fi' EXIT
  node --test tests/unit/node/*.test.mjs
}

run_webui() {
  npm test --prefix tests/e2e/openhands-webui
}

case "$SUITE" in
  unit)
    "$TEST_PYTHON" -m pytest tests/unit
    run_node_unit
    ;;
  webui)
    run_webui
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
    run_webui
    ;;
  *)
    echo "Usage: $0 [unit|webui|integration|sdk|smoke|system|coverage|all]" >&2
    exit 2
    ;;
esac
