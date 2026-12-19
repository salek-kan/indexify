#!/data/data/com.termux/files/usr/bin/bash
# Start Indexify continuously in a detached Termux tmux session with wake-lock.
# Usage: ./ops/termux_start.sh [profile_path] [extra_cli_args...]

set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROFILE="${1:-profiles/watec_wtc.json}"
shift || true
SESSION="indexify"
LOG_DIR="${APP_DIR}/logs"
mkdir -p "${LOG_DIR}"

if command -v termux-wake-lock >/dev/null 2>&1; then
  termux-wake-lock
fi

if tmux has-session -t "${SESSION}" 2>/dev/null; then
  echo "Session '${SESSION}' is already running. Attach with: tmux attach -t ${SESSION}"
  exit 0
fi

CMD="cd \"${APP_DIR}\" && python watch.py run --profile \"${PROFILE}\" --continuous $* 2>&1 | tee -a \"${LOG_DIR}/watcher.log\""
tmux new-session -d -s "${SESSION}" "${CMD}"
echo "Started Indexify in tmux session '${SESSION}' (profile: ${PROFILE})."
echo "Attach anytime: tmux attach -t ${SESSION}"
echo "Stop anytime:   ./ops/termux_stop.sh"
