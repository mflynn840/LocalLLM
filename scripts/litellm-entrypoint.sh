#!/bin/sh
set -eu

case "${LITELLM_MASTER_KEY:-}" in
    ""|sk-local-dev-change-me|generate-with-install|local-no-auth)
        echo "LITELLM_MASTER_KEY must be set to a generated, non-placeholder secret." >&2
        exit 1
        ;;
esac
if [ "${#LITELLM_MASTER_KEY}" -lt 32 ]; then
    echo "LITELLM_MASTER_KEY must contain at least 32 characters." >&2
    exit 1
fi

exec /app/docker-entrypoint.sh "$@"
