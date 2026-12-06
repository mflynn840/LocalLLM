#!/usr/bin/env bash
set -Eeuo pipefail

TASK_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
OUTPUT="${TASK_DIR}/environment/vendor-packages.lock"
FORCE=0

while (($#)); do
  case "$1" in
    --output)
      [[ $# -ge 2 ]] || { echo '--output requires a path' >&2; exit 2; }
      OUTPUT="$2"
      shift 2
      ;;
    --force)
      FORCE=1
      shift
      ;;
    *)
      echo "Unknown argument: $1" >&2
      echo 'Usage: lock_vendor_packages.sh [--output PATH] [--force]' >&2
      exit 2
      ;;
  esac
done

for variable in HAILO_DFC_WHEEL_PATH HAILORT_DEB_PATH HAILORT_DRIVER_DEB_PATH; do
  if [[ -z "${!variable:-}" || ! -f "${!variable}" ]]; then
    echo "Provide ${variable} from the authorized Hailo download." >&2
    exit 2
  fi
  filename="$(basename -- "${!variable}")"
  if [[ "${filename}" == *[[:space:]]* ]]; then
    echo "Vendor package filenames cannot contain whitespace: ${filename}" >&2
    exit 2
  fi
done

if [[ -e "${OUTPUT}" && "${FORCE}" != 1 ]]; then
  echo "Lock already exists: ${OUTPUT} (use --force only when intentionally changing SDK inputs)." >&2
  exit 2
fi

mkdir -p -- "$(dirname -- "${OUTPUT}")"
TEMP="$(mktemp "${OUTPUT}.tmp.XXXXXX")"
trap 'rm -f -- "${TEMP}"' EXIT
{
  echo '# sha256-lock-v1; package names and hashes only, never vendor package data.'
  for record in \
    "HAILO_DFC_WHEEL_PATH=${HAILO_DFC_WHEEL_PATH}" \
    "HAILORT_DEB_PATH=${HAILORT_DEB_PATH}" \
    "HAILORT_DRIVER_DEB_PATH=${HAILORT_DRIVER_DEB_PATH}"; do
    variable="${record%%=*}"
    path="${record#*=}"
    digest="$(sha256sum -- "${path}" | awk '{print $1}')"
    printf '%s %s %s\n' "${variable}" "$(basename -- "${path}")" "${digest}"
  done
} >"${TEMP}"
chmod 0644 "${TEMP}"
mv -f -- "${TEMP}" "${OUTPUT}"
trap - EXIT
echo "Wrote vendor input lock: ${OUTPUT}"
