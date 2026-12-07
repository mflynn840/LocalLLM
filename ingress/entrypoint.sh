#!/bin/sh
set -eu

case "${BACKEND_BIND_ADDRESS:-127.0.0.1}" in
    127.0.0.1|localhost|::1)
        ;;
    *)
        case "${ALLOW_LAN_EXPOSURE:-false}" in
            1|true|yes|on) ;;
            *) echo "LAN LiteLLM binding requires ALLOW_LAN_EXPOSURE=true." >&2; exit 1 ;;
        esac
        ;;
esac

case "${OPENHANDS_BIND_ADDRESS:-127.0.0.1}" in
    127.0.0.1|localhost|::1)
        ;;
    *)
        case "${ALLOW_LAN_EXPOSURE:-false}" in
            1|true|yes|on) ;;
            *) echo "LAN OpenHands binding requires ALLOW_LAN_EXPOSURE=true." >&2; exit 1 ;;
        esac
        ;;
esac

ip route del default
exec su-exec nginx nginx -g 'daemon off;'
