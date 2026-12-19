#!/data/data/com.termux/files/usr/bin/bash
# Copy this script into ~/.termux/boot/ to auto-start Indexify after reboot.
# Requires the Termux:Boot Android add-on app (installed from F-Droid).

set -euo pipefail

termux-wake-lock || true
APP_DIR="${HOME}/indexify"
PROFILE="${APP_DIR}/profiles/watec_wtc.json"

# Optional: export notification secrets here or in ~/.bashrc
# export INDEXIFY_NTFY_TOPIC="your-private-wtc-topic"
# export INDEXIFY_TELEGRAM_TOKEN="123456:ABC..."
# export INDEXIFY_TELEGRAM_CHAT_ID="987654321"

if [ -x "${APP_DIR}/ops/termux_start.sh" ]; then
  "${APP_DIR}/ops/termux_start.sh" "${PROFILE}"
fi
