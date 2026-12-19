#!/data/data/com.termux/files/usr/bin/bash
# Stop the detached Termux tmux watcher session and release wake-lock.

set -euo pipefail

SESSION="indexify"
if tmux has-session -t "${SESSION}" 2>/dev/null; then
  tmux kill-session -t "${SESSION}"
  echo "Stopped tmux session '${SESSION}'."
else
  echo "No active tmux session '${SESSION}'."
fi

if command -v termux-wake-unlock >/dev/null 2>&1; then
  termux-wake-unlock
fi
