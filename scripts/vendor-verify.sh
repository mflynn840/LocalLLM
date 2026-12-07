#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
while IFS= read -r manifest; do
    vendor_dir="${manifest%/*}"
    (cd "$ROOT/$vendor_dir" && sha256sum -c --quiet VENDOR_MANIFEST.sha256)
done < <(find "$ROOT/services/openhands/third_party" -name VENDOR_MANIFEST.sha256 -type f -print | sort | sed "s#^$ROOT/##")
