"""Interactive profile setup wizard for shares, gradient, and alerts."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

from indexify.models.config import NotifyConfig, WatchProfile
from indexify.runtime.loader import parse_gradient_spec


def _prompt(label: str, default: str = "") -> str:
	"""Prompt the user on stdin and return input or a default value.

	Args:
		label: Prompt label shown to the user.
		default: Default returned when the user presses Enter.

	Returns:
		Trimmed response string.
	"""
	suffix = f" [{default}]" if default else ""
	val = input(f"{label}{suffix}: ").strip()
	return val if val else default


def build_profile_interactive() -> WatchProfile:
	"""Interactively collect symbol, shares, gradient, and alert channel.

	Returns:
		Constructed WatchProfile ready to save as JSON.
	"""
	name = _prompt("Profile name", "watec_custom")
	symbol = _prompt(
		"Symbol or ISIN (MA0000012924, MASI, ^GSPC)", "MA0000012924"
	)
	provider = _prompt("Provider (auto, medias24, yahoo)", "auto")
	ccy = _prompt("Currency", "MAD")
	entry = float(_prompt("Entry / baseline price", "255.0"))
	shares = int(_prompt("Total shares (0 for index watch)", "100"))
	grad_txt = _prompt(
		"Exit gradient price:pct (e.g. 320:20,360:25,395:35,405:20)",
		"320:20,360:25,395:35,405:20",
	)
	channel = _prompt("Alert channel (ntfy, telegram, console)", "ntfy")
	ntfy_topic = ""
	tg_token = ""
	tg_chat = ""
	if channel == "ntfy":
		ntfy_topic = _prompt(
			"ntfy.sh topic name", "indexify-wtc-alerts"
		)
	elif channel == "telegram":
		tg_token = _prompt(
			"Telegram bot token (blank for env)"
		)
		tg_chat = _prompt(
			"Telegram chat ID (blank for env)"
		)
	channels = (
		("console", channel) if channel != "console" else ("console",)
	)
	return WatchProfile(
		profile_name=name,
		symbol=symbol,
		display_name=name,
		provider=provider,
		currency=ccy,
		entry_price=entry,
		reference_price=entry,
		total_shares=shares,
		state_path=f"state/{name}.json",
		gradient=parse_gradient_spec(grad_txt),
		notify=NotifyConfig(
			channels=channels,
			ntfy_topic=ntfy_topic,
			telegram_token=tg_token,
			telegram_chat_id=tg_chat,
		),
	)


def save_profile(profile: WatchProfile, out_path: str | Path) -> Path:
	"""Serialize a WatchProfile to a human-editable JSON file.

	Args:
		profile: WatchProfile to write.
		out_path: Target JSON path.

	Returns:
		Resolved output Path.
	"""
	path = Path(out_path)
	path.parent.mkdir(parents=True, exist_ok=True)
	payload = json.dumps(dataclasses.asdict(profile), indent=2)
	path.write_text(payload + "\n", encoding="utf-8")
	return path
