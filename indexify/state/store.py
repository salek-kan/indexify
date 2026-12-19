"""Atomic local JSON state persistence and session date rollover."""

from __future__ import annotations

import dataclasses
import json
import os
from pathlib import Path

from indexify.models.alerts import WatcherState
from indexify.models.market import MarketQuote


def rollover_session_if_needed(
	state: WatcherState,
	session_date: str,
) -> bool:
	"""Reset intraday-only counters when a new local trading day starts.

	Preserves ``triggered_permanent`` exit rungs and ``all_time_high``
	across multi-day IPO rallies while resetting intraday ``session_high``,
	``ceiling_touched``, ``last_volume``, and ``triggered_daily`` keys.

	Args:
		state: Mutable WatcherState to update.
		session_date: Current exchange local date (``YYYY-MM-DD``).

	Returns:
		True if a session rollover was performed.
	"""
	if not session_date or state.session_date == session_date:
		return False
	is_first = not state.session_date
	state.session_date = session_date
	if is_first:
		return False
	state.session_high = 0.0
	state.last_volume = 0
	state.ceiling_touched = False
	state.triggered_daily.clear()
	return True


def load_state(
	state_path: str | Path,
	profile_name: str,
	symbol: str,
) -> WatcherState:
	"""Load WatcherState from JSON or create a fresh state if absent.

	Args:
		state_path: Path to the local JSON state file.
		profile_name: Active profile identifier.
		symbol: Active instrument symbol or ISIN.

	Returns:
		Loaded or freshly initialized WatcherState.
	"""
	path = Path(state_path)
	if not path.exists():
		return WatcherState(profile_name=profile_name, symbol=symbol)
	try:
		raw = json.loads(path.read_text(encoding="utf-8"))
	except (OSError, json.JSONDecodeError):
		return WatcherState(profile_name=profile_name, symbol=symbol)
	if not isinstance(raw, dict):
		return WatcherState(profile_name=profile_name, symbol=symbol)
	valid = {f.name for f in dataclasses.fields(WatcherState)}
	filtered = {k: v for k, v in raw.items() if k in valid}
	filtered.setdefault("profile_name", profile_name)
	filtered.setdefault("symbol", symbol)
	return WatcherState(**filtered)


def save_state(state_path: str | Path, state: WatcherState) -> None:
	"""Persist WatcherState atomically using a temporary file and replace.

	Args:
		state_path: Destination JSON file path.
		state: WatcherState instance to serialize.
	"""
	path = Path(state_path)
	path.parent.mkdir(parents=True, exist_ok=True)
	tmp_path = path.with_suffix(path.suffix + ".tmp")
	payload = json.dumps(dataclasses.asdict(state), indent=2)
	with tmp_path.open("w", encoding="utf-8") as handle:
		handle.write(payload)
		handle.flush()
		os.fsync(handle.fileno())
	os.replace(tmp_path, path)


def record_quote_snapshot(
	state: WatcherState,
	quote: MarketQuote,
	now_ts: float,
) -> None:
	"""Update state with the latest observed live quote values.

	Args:
		state: Mutable WatcherState to update.
		quote: Latest live MarketQuote.
		now_ts: Current UTC epoch timestamp.
	"""
	qt_changed = bool(
		quote.quote_time and quote.quote_time != state.last_quote_time
	)
	changed = (
		quote.price != state.last_price
		or quote.volume != state.last_volume
		or qt_changed
	)
	if changed or state.last_change_ts <= 0:
		state.last_change_ts = now_ts
	if quote.price is not None and quote.price > 0:
		state.last_price = quote.price
	if quote.volume >= 0:
		state.last_volume = quote.volume
	if quote.quote_time:
		state.last_quote_time = quote.quote_time
	state.last_ok_ts = now_ts
