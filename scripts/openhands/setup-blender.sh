#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VERSION="4.2.5"
ARCHIVE="blender-${VERSION}-linux-x64.tar.xz"
INSTALL_DIR="$ROOT/tools/blender-${VERSION}-linux-x64"
URL="https://download.blender.org/release/Blender4.2/${ARCHIVE}"
SHA256="cd28ab8164d88237c0c45a188ef7e4974bcb8c651de15fcbc3635166e584e4b3"

if [[ "$(uname -s)" != "Linux" || "$(uname -m)" != "x86_64" ]]; then
    echo "The OpenHands Blender setup currently supports Linux x86_64 only." >&2
    exit 2
fi

if [[ -x "$INSTALL_DIR/blender" ]]; then
    version_output="$("$INSTALL_DIR/blender" --version 2>/dev/null)"
    installed_version="${version_output%%$'\n'*}"
    if [[ "$installed_version" == "Blender $VERSION"* ]]; then
        echo "Blender $VERSION is already installed at $INSTALL_DIR."
        exit 0
    fi
    echo "Found Blender at $INSTALL_DIR, but its version is '$installed_version' (expected $VERSION)." >&2
    echo "Move that installation aside, then rerun this script." >&2
    exit 1
fi

for command in curl sha256sum tar; do
    command -v "$command" >/dev/null || { echo "Required command not found: $command" >&2; exit 1; }
done

mkdir -p "$ROOT/tools"
temp_dir="$(mktemp -d "$ROOT/tools/.blender-${VERSION}.XXXXXX")"
cleanup() { rm -rf -- "$temp_dir"; }
trap cleanup EXIT

echo "Downloading official Blender $VERSION Linux x86_64 archive..."
curl --fail --location --retry 3 --retry-delay 2 --output "$temp_dir/$ARCHIVE" "$URL"
printf '%s  %s\n' "$SHA256" "$temp_dir/$ARCHIVE" | sha256sum --check --status || {
    echo "Blender archive checksum did not match the pinned official SHA-256." >&2
    exit 1
}

tar --extract --xz --file "$temp_dir/$ARCHIVE" --directory "$temp_dir"
[[ -x "$temp_dir/blender-${VERSION}-linux-x64/blender" ]] || {
    echo "The verified Blender archive did not contain the expected executable." >&2
    exit 1
}
mv -- "$temp_dir/blender-${VERSION}-linux-x64" "$INSTALL_DIR"
version_output="$("$INSTALL_DIR/blender" --version 2>/dev/null)"
installed_version="${version_output%%$'\n'*}"
[[ "$installed_version" == "Blender $VERSION"* ]] || {
    echo "Installed Blender reported '$installed_version', expected $VERSION." >&2
    exit 1
}
echo "Installed Blender $VERSION at $INSTALL_DIR."
