"""ntfy.sh HTTP push notification sender using Python stdlib only."""

from __future__ import annotations

import urllib.parse
import urllib.request

from indexify.models.alerts import AlertEvent
from indexify.notify.formatter import ntfy_priority, ntfy_tags


def send_ntfy_alert(
	event: AlertEvent,
	base_url: str,
	topic: str,
	token: str = "",
	timeout: float = 10.0,
) -> None:
	"""Publish an AlertEvent to an ntfy.sh or self-hosted ntfy topic.

	Args:
		event: AlertEvent to send.
		base_url: Base ntfy URL (e.g. ``https://ntfy.sh``).
		topic: Destination ntfy topic subscribed on the user's phone.
		token: Optional Bearer token for protected topics.
		timeout: Socket timeout in seconds.

	Raises:
		ValueError: If topic is empty.
		urllib.error.URLError: On network or HTTP delivery error.
	"""
	clean_topic = topic.strip().lstrip("/")
	if not clean_topic:
		raise ValueError("ntfy_topic is required for ntfy channel.")
	root = base_url.rstrip("/")
	encoded = urllib.parse.quote(clean_topic, safe="")
	url = f"{root}/{encoded}"
	title_raw = event.title.encode("ascii", errors="ignore")
	title_safe = title_raw.decode("ascii")
	headers = {
		"Title": title_safe or "Indexify Alert",
		"Priority": ntfy_priority(event.severity),
		"Tags": ntfy_tags(event.severity),
		"Content-Type": "text/plain; charset=utf-8",
	}
	if token.strip():
		headers["Authorization"] = f"Bearer {token.strip()}"
	data = event.body.encode("utf-8")
	req = urllib.request.Request(
		url, data=data, headers=headers, method="POST"
	)
	with urllib.request.urlopen(req, timeout=timeout):
		return
