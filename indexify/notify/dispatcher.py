"""Multi-channel notification router with env-var secret resolution."""

from __future__ import annotations

import os
import sys

from indexify.models.alerts import AlertEvent
from indexify.models.config import NotifyConfig
from indexify.notify.ntfy import send_ntfy_alert
from indexify.notify.telegram import send_telegram_alert
from indexify.notify.termux_local import (
	send_console_alert,
	send_termux_notification,
)


def resolve_secret(configured: str, env_var: str) -> str:
	"""Return a configured value or fall back to an environment variable.

	Args:
		configured: Value stored in the watch profile JSON.
		env_var: Env var name checked when configured is empty.

	Returns:
		Resolved string value (possibly empty).
	"""
	if configured.strip():
		return configured.strip()
	return os.environ.get(env_var, "").strip()


def dispatch_single_alert(event: AlertEvent, cfg: NotifyConfig) -> bool:
	"""Deliver one AlertEvent across all configured channels safely.

	Args:
		event: AlertEvent to dispatch.
		cfg: Notification configuration with channels and credentials.

	Returns:
		True if at least one channel succeeded.
	"""
	delivered = False
	channels = cfg.channels or ("console",)
	for channel in channels:
		key = channel.lower().strip()
		try:
			if key == "console":
				send_console_alert(event)
				delivered = True
			elif key == "ntfy":
				topic = resolve_secret(
					cfg.ntfy_topic, "INDEXIFY_NTFY_TOPIC"
				)
				token = resolve_secret(
					cfg.ntfy_token, "INDEXIFY_NTFY_TOKEN"
				)
				send_ntfy_alert(
					event, cfg.ntfy_url, topic, token
				)
				delivered = True
			elif key == "telegram":
				tok = resolve_secret(
					cfg.telegram_token,
					"INDEXIFY_TELEGRAM_TOKEN",
				)
				chat = resolve_secret(
					cfg.telegram_chat_id,
					"INDEXIFY_TELEGRAM_CHAT_ID",
				)
				send_telegram_alert(event, tok, chat)
				delivered = True
			elif key == "termux":
				send_termux_notification(event)
				delivered = True
		except Exception as exc:
			print(
				f"[notify:{key}] failed: {exc}",
				file=sys.stderr,
				flush=True,
			)
	return delivered


def dispatch_events(
	events: list[AlertEvent],
	cfg: NotifyConfig,
) -> int:
	"""Dispatch a list of AlertEvent objects in order.

	Args:
		events: Sequence of AlertEvent objects.
		cfg: Notification configuration.

	Returns:
		Number of events delivered to at least one channel.
	"""
	sent = 0
	for event in events:
		if dispatch_single_alert(event, cfg):
			sent += 1
	return sent
