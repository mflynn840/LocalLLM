#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname -- "$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")")"

BASE_IMAGE="$(<environment/base-image.lock)"
[[ -n "${BASE_IMAGE}" ]] || { echo 'environment/base-image.lock is empty' >&2; exit 2; }
command -v cc >/dev/null || { echo 'A C11 compiler is required' >&2; exit 2; }
mkdir -p reports
cc -std=c11 -Wall -Wextra -Werror ../public_tests/test_public.c -I. -o /tmp/spsc-public-test
/tmp/spsc-public-test
echo "C11 workspace prepared against ${BASE_IMAGE}"
