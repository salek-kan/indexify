"""Telegram Bot API push notification sender using Python stdlib only."""

from __future__ import annotations

import json
import urllib.request

from indexify.models.alerts import AlertEvent
from indexify.notify.formatter import format_telegram_text


def send_telegram_alert(
	event: AlertEvent,
	bot_token: str,
	chat_id: str,
	timeout: float = 10.0,
) -> None:
	"""Deliver an AlertEvent via the Telegram Bot ``sendMessage`` API.

	Args:
		event: AlertEvent to send.
		bot_token: Bot token created via BotFather.
		chat_id: Target user, group, or channel chat ID.
		timeout: Socket timeout in seconds.

	Raises:
		ValueError: If bot_token or chat_id is missing.
		urllib.error.URLError: On network or HTTP delivery failure.
	"""
	token = bot_token.strip()
	target = str(chat_id).strip()
	if not token or not target:
		raise ValueError(
			"telegram_token and telegram_chat_id are required."
		)
	url = f"https://api.telegram.org/bot{token}/sendMessage"
	payload = json.dumps(
		{
			"chat_id": target,
			"text": format_telegram_text(event),
			"disable_web_page_preview": True,
		}
	).encode("utf-8")
	headers = {"Content-Type": "application/json; charset=utf-8"}
	req = urllib.request.Request(
		url, data=payload, headers=headers, method="POST"
	)
	with urllib.request.urlopen(req, timeout=timeout):
		return
