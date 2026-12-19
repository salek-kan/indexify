"""Yahoo Finance v8 chart API provider for global indices and equities."""

from __future__ import annotations

import datetime
import time
import urllib.parse
from typing import Any

from indexify.models.market import MarketQuote, ProviderError, QuoteStatus
from indexify.providers.http_client import fetch_json, parse_float, parse_int

YAHOO_HOSTS = (
	"https://query1.finance.yahoo.com",
	"https://query2.finance.yahoo.com",
)


def _format_epoch_utc(epoch: Any) -> str:
	"""Format a Unix epoch timestamp as a concise UTC ISO string.

	Args:
		epoch: Numeric epoch timestamp from Yahoo Finance metadata.

	Returns:
		Formatted UTC timestamp string, or empty string if unavailable.
	"""
	val = parse_float(epoch)
	if val is None or val <= 0:
		return ""
	dt = datetime.datetime.fromtimestamp(val, tz=datetime.timezone.utc)
	return dt.strftime("%Y-%m-%d %H:%M:%S UTC")


def _build_yahoo_quote(
	symbol: str,
	payload: dict[str, Any],
	now_ts: float,
) -> MarketQuote:
	"""Convert a Yahoo Finance v8 chart response into a MarketQuote.

	Args:
		symbol: Requested global ticker or index (e.g. ``^GSPC``).
		payload: Decoded JSON response from the v8 chart API.
		now_ts: Current UTC epoch timestamp.

	Returns:
		Normalized MarketQuote populated from Yahoo metadata and bars.

	Raises:
		ProviderError: If the chart response contains an API error.
	"""
	chart = payload.get("chart")
	if not isinstance(chart, dict):
		raise ProviderError(
			"yahoo missing chart block", provider="yahoo"
		)
	if chart.get("error"):
		raise ProviderError(
			f"yahoo: {chart['error']}", provider="yahoo"
		)
	results = chart.get("result") or []
	if not results or not isinstance(results[0], dict):
		raise ProviderError(
			f"yahoo empty for {symbol}", provider="yahoo"
		)
	meta = results[0].get("meta") or {}
	price = parse_float(meta.get("regularMarketPrice"))
	prev = parse_float(
		meta.get("chartPreviousClose")
		or meta.get("previousClose")
	)
	change_pct = None
	if price is not None and prev is not None and prev > 0:
		change_pct = ((price - prev) / prev) * 100.0
	high = parse_float(meta.get("regularMarketDayHigh"))
	low = parse_float(meta.get("regularMarketDayLow"))
	status = (
		QuoteStatus.LIVE
		if price is not None and price > 0
		else QuoteStatus.STALE
	)
	return MarketQuote(
		symbol=str(meta.get("symbol") or symbol),
		name=str(
			meta.get("shortName")
			or meta.get("longName")
			or meta.get("symbol")
			or symbol
		),
		provider="yahoo",
		currency=str(meta.get("currency") or "USD"),
		price=price,
		prev_close=prev,
		open_price=parse_float(meta.get("regularMarketOpen")),
		day_high=high if high and high > 0 else None,
		day_low=low if low and low > 0 else None,
		volume=parse_int(meta.get("regularMarketVolume")),
		change_pct=change_pct,
		quote_time=_format_epoch_utc(meta.get("regularMarketTime")),
		fetched_at=now_ts,
		status=status,
	)


class YahooFinanceProvider:
	"""Global market provider using Yahoo Finance v8 chart endpoints.

	Supports global indices (``^GSPC``, ``^IXIC``, ``^FCHI``, ``^GDAXI``,
	``^FTSE``, ``^N225``), stocks, ETFs, and crypto pairs with automatic
	failover between ``query1`` and ``query2`` hosts.

	Attributes:
		timeout: Request timeout in seconds.
		_host_index: Active host index rotated on failures.
	"""

	def __init__(self, timeout: float = 10.0) -> None:
		"""Initialize the Yahoo Finance provider.

		Args:
			timeout: HTTP socket timeout in seconds.
		"""
		self.timeout = timeout
		self._host_index = 0

	def fetch_quote(self, symbol: str) -> MarketQuote:
		"""Fetch a live global quote from Yahoo Finance v8 chart API.

		Args:
			symbol: Yahoo Finance ticker or index (e.g. ``^GSPC``).

		Returns:
			Normalized MarketQuote.

		Raises:
			ProviderError: When all Yahoo hosts fail or rate-limit.
		"""
		now_ts = time.time()
		encoded = urllib.parse.quote(symbol.strip(), safe="")
		last_exc: ProviderError | None = None
		for offset in range(len(YAHOO_HOSTS)):
			idx = (self._host_index + offset) % len(YAHOO_HOSTS)
			host = YAHOO_HOSTS[idx]
			url = (
				f"{host}/v8/finance/chart/{encoded}"
				"?interval=5m&range=1d"
			)
			try:
				data = fetch_json(
					url, "yahoo", timeout=self.timeout
				)
				self._host_index = idx
				return _build_yahoo_quote(symbol, data, now_ts)
			except ProviderError as exc:
				last_exc = exc
		raise last_exc or ProviderError(
			f"yahoo failed for {symbol}", provider="yahoo"
		)
