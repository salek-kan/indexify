"""Offline tick-tape replay provider for deterministic simulations."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from indexify.models.market import MarketQuote, QuoteStatus
from indexify.providers.http_client import parse_float, parse_int


def load_replay_tape(tape_path: str | Path) -> list[dict[str, Any]]:
	"""Load a JSON list of simulated quote ticks from disk.

	Args:
		tape_path: Path to a JSON file containing tick dictionaries.

	Returns:
		List of raw tick dictionaries.

	Raises:
		ValueError: If the JSON file does not contain a list.
	"""
	raw = json.loads(Path(tape_path).read_text(encoding="utf-8"))
	if not isinstance(raw, list):
		raise ValueError("Replay tape JSON must be a list of ticks.")
	return raw


class ReplayProvider:
	"""Replays pre-recorded market ticks for pre-IPO dry runs and tests.

	Attributes:
		ticks: Sequence of tick dictionaries to emit in order.
		currency: Default currency if omitted in a tick.
		_cursor: Next tick index to return.
	"""

	def __init__(
		self,
		ticks: list[dict[str, Any]],
		currency: str = "MAD",
	) -> None:
		"""Initialize a ReplayProvider from an in-memory tick sequence.

		Args:
			ticks: Ordered list of tick dictionaries.
			currency: Default quote currency code.
		"""
		self.ticks = ticks
		self.currency = currency
		self._cursor = 0

	def has_more(self) -> bool:
		"""Return True while unread ticks remain in the replay tape.

		Returns:
			True if another tick can be fetched.
		"""
		return self._cursor < len(self.ticks)

	def fetch_quote(self, symbol: str) -> MarketQuote:
		"""Return the next simulated MarketQuote in the sequence.

		Args:
			symbol: Instrument symbol or ISIN being simulated.

		Returns:
			Normalized MarketQuote built from the next tick.
		"""
		idx = min(self._cursor, max(0, len(self.ticks) - 1))
		tick = self.ticks[idx] if self.ticks else {}
		self._cursor += 1
		raw_status = str(tick.get("status", "LIVE")).upper()
		status = QuoteStatus(raw_status)
		price = parse_float(tick.get("price"))
		return MarketQuote(
			symbol=str(tick.get("symbol") or symbol),
			name=str(tick.get("name") or symbol),
			provider="replay",
			currency=str(tick.get("currency") or self.currency),
			price=price,
			prev_close=parse_float(tick.get("prev_close")),
			open_price=parse_float(tick.get("open_price")),
			day_high=parse_float(tick.get("day_high")),
			day_low=parse_float(tick.get("day_low")),
			volume=parse_int(tick.get("volume")),
			turnover=parse_float(tick.get("turnover")),
			change_pct=parse_float(tick.get("change_pct")),
			quote_time=str(
				tick.get("quote_time") or f"tick-{idx + 1}"
			),
			fetched_at=(
				parse_float(tick.get("fetched_at"))
				or time.time()
			),
			status=status,
		)
