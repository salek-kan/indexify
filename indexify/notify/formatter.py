"""Formatting helpers mapping AlertEvent severity to push metadata."""

from __future__ import annotations

import datetime

from indexify.models.alerts import AlertEvent, AlertSeverity

NTFY_PRIORITIES = {
	AlertSeverity.INFO: "3",
	AlertSeverity.WARNING: "4",
	AlertSeverity.HIGH: "4",
	AlertSeverity.CRITICAL: "5",
}

NTFY_TAGS = {
	AlertSeverity.INFO: "information_source,chart_with_upwards_trend",
	AlertSeverity.WARNING: "warning",
	AlertSeverity.HIGH: "moneybag,chart_with_upwards_trend",
	AlertSeverity.CRITICAL: "rotating_light,bangbang",
}


def ntfy_priority(severity: AlertSeverity) -> str:
	"""Return ntfy numeric priority (1-5) for an AlertSeverity.

	Args:
		severity: Alert severity enum value.

	Returns:
		String priority header value accepted by ntfy.
	"""
	return NTFY_PRIORITIES.get(severity, "3")


def ntfy_tags(severity: AlertSeverity) -> str:
	"""Return comma-separated ntfy emoji tags for an AlertSeverity.

	Args:
		severity: Alert severity enum value.

	Returns:
		Comma-separated ntfy tag list.
	"""
	return NTFY_TAGS.get(severity, "bell")


def format_console_alert(event: AlertEvent) -> str:
	"""Render an AlertEvent for readable terminal and tmux output.

	Args:
		event: AlertEvent to render.

	Returns:
		Formatted multi-line string with UTC timestamp.
	"""
	stamp = datetime.datetime.now(datetime.timezone.utc).strftime(
		"%Y-%m-%d %H:%M:%S UTC"
	)
	bar = "=" * 56
	return (
		f"\n{bar}\n"
		f"[{stamp}] [{event.severity.value}] {event.title}\n"
		f"{event.body}\n"
		f"{bar}"
	)


def format_telegram_text(event: AlertEvent) -> str:
	"""Render an AlertEvent as clean plain text for Telegram Bot API.

	Args:
		event: AlertEvent to format.

	Returns:
		Concise plain-text message body.
	"""
	return f"[{event.severity.value}] {event.title}\n\n{event.body}"
