#!/data/data/com.termux/files/usr/bin/bash
# Start Indexify continuously in a detached Termux tmux session with wake-lock.
# Usage: ./ops/termux_start.sh [profile_path] [extra_cli_args...]

set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SESSION="indexify"
LOG_DIR="${APP_DIR}/logs"
LOG_FILE="${LOG_DIR}/watcher.log"
mkdir -p "${LOG_DIR}"

if ! command -v tmux >/dev/null 2>&1; then
  echo "Error: tmux is not installed. Run: pkg install -y tmux" >&2
  exit 1
fi

PYTHON_BIN="$(command -v python3 || command -v python || true)"
if [ -z "${PYTHON_BIN}" ]; then
  echo "Error: python is not installed. Run: pkg install -y python" >&2
  exit 1
fi

PROFILE=""
HAS_PROFILE_FLAG=0
for arg in "$@"; do
  if [ "${arg}" = "--profile" ]; then
    HAS_PROFILE_FLAG=1
    break
  fi
done

if [ "${HAS_PROFILE_FLAG}" -eq 0 ]; then
  if [ $# -gt 0 ] && [[ "$1" != -* ]]; then
    PROFILE="$1"
    shift
  else
    PROFILE="profiles/watec_wtc.json"
  fi
  if [ ! -f "${APP_DIR}/${PROFILE}" ] && [ ! -f "${PROFILE}" ]; then
    echo "Error: profile not found: ${PROFILE}" >&2
    echo "Available profiles:" >&2
    ls -1 "${APP_DIR}/profiles/"*.json >&2 || true
    exit 1
  fi
fi

if command -v termux-wake-lock >/dev/null 2>&1; then
  termux-wake-lock
fi

if tmux has-session -t "${SESSION}" 2>/dev/null; then
  echo "Session '${SESSION}' is already running. Attach with: tmux attach -t ${SESSION}"
  exit 0
fi

ARGS=()
if [ -n "${PROFILE}" ]; then
  ARGS+=(--profile "${PROFILE}")
fi
ARGS+=(--continuous)
for arg in "$@"; do
  ARGS+=("${arg}")
done

ESCAPED_ARGS=""
for arg in "${ARGS[@]}"; do
  ESCAPED_ARGS+=" $(printf '%q' "${arg}")"
done

CMD="cd $(printf '%q' "${APP_DIR}") && PYTHONUNBUFFERED=1 $(printf '%q' "${PYTHON_BIN}") watch.py run${ESCAPED_ARGS} 2>&1 | tee -a $(printf '%q' "${LOG_FILE}")"
tmux new-session -d -s "${SESSION}" "bash -c $(printf '%q' "${CMD}")"

sleep 1
if ! tmux has-session -t "${SESSION}" 2>/dev/null; then
  echo "Error: tmux session '${SESSION}' exited immediately." >&2
  echo "Last log lines from ${LOG_FILE}:" >&2
  tail -n 20 "${LOG_FILE}" >&2 || true
  exit 1
fi

echo "Started Indexify in tmux session '${SESSION}'."
echo "Latest output:"
tail -n 5 "${LOG_FILE}" || true
echo ""
echo "Attach anytime: tmux attach -t ${SESSION}"
echo "Stop anytime:   ./ops/termux_stop.sh"
