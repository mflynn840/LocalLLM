#!/usr/bin/env bash
set -Eeuo pipefail

TASK_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
LOCK_FILE="${HAILO_VENDOR_LOCK_PATH:-${TASK_DIR}/environment/vendor-packages.lock}"
TARGET="${ENGBENCH_HAILO_SSH_TARGET:-}"
MODE="check"

while (($#)); do
  case "$1" in
    --check)
      MODE="check"
      shift
      ;;
    --install)
      MODE="install"
      shift
      ;;
    *)
      echo "Unknown argument: $1" >&2
      echo 'Usage: setup_jetson.sh [--check|--install]' >&2
      exit 2
      ;;
  esac
done

if [[ ! "${TARGET}" =~ ^[A-Za-z0-9_.@-]+$ ]]; then
  echo 'Set ENGBENCH_HAILO_SSH_TARGET to a configured SSH alias or hostname.' >&2
  exit 2
fi
for variable in HAILORT_DEB_PATH HAILORT_DRIVER_DEB_PATH; do
  if [[ -z "${!variable:-}" || ! -f "${!variable}" ]]; then
    echo "Provide ${variable} from the authorized Hailo download." >&2
    exit 2
  fi
  filename="$(basename -- "${!variable}")"
  if [[ ! "${filename}" =~ ^[A-Za-z0-9_.+-]+\.deb$ ]]; then
    echo "Unexpected package filename: ${filename}" >&2
    exit 2
  fi
done
if [[ ! -f "${LOCK_FILE}" || -L "${LOCK_FILE}" ]]; then
  echo "Vendor input lock is missing or unsafe: ${LOCK_FILE}" >&2
  exit 2
fi

RUNTIME_PACKAGE="$(dpkg-deb -f "${HAILORT_DEB_PATH}" Package)"
RUNTIME_VERSION="$(dpkg-deb -f "${HAILORT_DEB_PATH}" Version)"
RUNTIME_ARCH="$(dpkg-deb -f "${HAILORT_DEB_PATH}" Architecture)"
DRIVER_PACKAGE="$(dpkg-deb -f "${HAILORT_DRIVER_DEB_PATH}" Package)"
DRIVER_VERSION="$(dpkg-deb -f "${HAILORT_DRIVER_DEB_PATH}" Version)"
DRIVER_ARCH="$(dpkg-deb -f "${HAILORT_DRIVER_DEB_PATH}" Architecture)"
if [[ "${RUNTIME_PACKAGE}" != hailort || "${RUNTIME_ARCH}" != arm64 ]]; then
  echo "Expected the ARM64 hailort runtime package; got ${RUNTIME_PACKAGE} ${RUNTIME_ARCH}." >&2
  exit 2
fi
if [[ "${DRIVER_PACKAGE}" != hailort-pcie-driver || "${DRIVER_ARCH}" != all ]]; then
  echo "Expected the architecture-independent hailort-pcie-driver package; got ${DRIVER_PACKAGE} ${DRIVER_ARCH}." >&2
  exit 2
fi
if [[ "${RUNTIME_VERSION}" != "${DRIVER_VERSION}" ]]; then
  echo "HailoRT runtime and driver versions differ: ${RUNTIME_VERSION} vs ${DRIVER_VERSION}." >&2
  exit 2
fi

declare -A LOCKED_FILES=() LOCKED_HASHES=()
while IFS=' ' read -r key filename digest extra; do
  [[ -z "${key}" || "${key}" == \#* ]] && continue
  if [[ -n "${extra:-}" || ! "${digest:-}" =~ ^[0-9a-f]{64}$ ]]; then
    echo "Malformed vendor lock entry for ${key}." >&2
    exit 2
  fi
  case "${key}" in
    HAILO_DFC_WHEEL_PATH|HAILORT_DEB_PATH|HAILORT_DRIVER_DEB_PATH) ;;
    *) echo "Unexpected vendor lock key: ${key}" >&2; exit 2 ;;
  esac
  LOCKED_FILES["${key}"]="${filename}"
  LOCKED_HASHES["${key}"]="${digest}"
done <"${LOCK_FILE}"
if ((${#LOCKED_FILES[@]} != 3)); then
  echo 'Vendor lock must contain the DFC wheel and both Jetson runtime packages.' >&2
  exit 2
fi
for variable in HAILORT_DEB_PATH HAILORT_DRIVER_DEB_PATH; do
  path="${!variable}"
  filename="$(basename -- "${path}")"
  digest="$(sha256sum -- "${path}" | awk '{print $1}')"
  if [[ "${LOCKED_FILES[${variable}]}" != "${filename}" || "${LOCKED_HASHES[${variable}]}" != "${digest}" ]]; then
    echo "Package differs from ${LOCK_FILE}: ${filename}" >&2
    exit 2
  fi
done

SSH=(ssh -o BatchMode=yes -o ConnectTimeout=8 "${TARGET}")
if [[ "${MODE}" == install ]]; then
  REMOTE_DIR="$("${SSH[@]}" 'mktemp -d /tmp/engbench-hailo-install.XXXXXXXX')"
  if [[ ! "${REMOTE_DIR}" =~ ^/tmp/engbench-hailo-install\.[A-Za-z0-9]+$ ]]; then
    echo 'Remote temporary directory had an unexpected path.' >&2
    exit 1
  fi
  cleanup() { "${SSH[@]}" "rm -rf -- '${REMOTE_DIR}'" >/dev/null 2>&1 || true; }
  trap cleanup EXIT
  scp -o BatchMode=yes -o ConnectTimeout=8 -- \
    "${HAILORT_DEB_PATH}" "${HAILORT_DRIVER_DEB_PATH}" "${TARGET}:${REMOTE_DIR}/"
  RUNTIME_FILENAME="$(basename -- "${HAILORT_DEB_PATH}")"
  DRIVER_FILENAME="$(basename -- "${HAILORT_DRIVER_DEB_PATH}")"
  REMOTE_INSTALL="sudo apt-get install -y --no-install-recommends '${REMOTE_DIR}/${RUNTIME_FILENAME}' '${REMOTE_DIR}/${DRIVER_FILENAME}'"
  ssh -tt -o ConnectTimeout=8 "${TARGET}" "${REMOTE_INSTALL}"
fi

"${SSH[@]}" bash -s -- "${RUNTIME_VERSION}" "${DRIVER_VERSION}" <<'REMOTE_CHECK'
set -Eeuo pipefail
runtime_version="$1"
driver_version="$2"
test "$(uname -m)" = aarch64
test "$(dpkg --print-architecture)" = arm64
test "$(dpkg-query -W -f='${Version}' hailort)" = "${runtime_version}"
test "$(dpkg-query -W -f='${Version}' hailort-pcie-driver)" = "${driver_version}"
identify="$(hailortcli fw-control identify)"
printf '%s\n' "${identify}" | grep -Fq 'Device Architecture: HAILO8'
test -c /dev/hailo0
printf 'Jetson Hailo-8 runtime verified: HailoRT %s\n' "${runtime_version}"
REMOTE_CHECK
