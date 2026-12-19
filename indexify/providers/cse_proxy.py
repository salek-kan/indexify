"""Optional Casablanca Bourse JSON proxy fallback provider."""

from __future__ import annotations

import time
import urllib.parse
from typing import Any

from indexify.models.market import MarketQuote, ProviderError, QuoteStatus
from indexify.providers.http_client import fetch_json, parse_float, parse_int

CSE_PROXY_BASE = (
	"https://www.casablanca-bourse.com/api/proxy/fr/api/"
	"bourse_data/instrument_history"
)


def _parse_cse_row(
	symbol: str,
	row: dict[str, Any],
	now_ts: float,
) -> MarketQuote:
	"""Convert a Casablanca Bourse JSON-API row into a MarketQuote.

	Args:
		symbol: Requested ISIN or ticker symbol.
		row: Single JSON-API resource item from instrument_history.
		now_ts: Current UTC epoch timestamp.

	Returns:
		Normalized MarketQuote.
	"""
	attrs = row.get("attributes") if isinstance(row, dict) else {}
	if not isinstance(attrs, dict):
		attrs = {}
	price = parse_float(
		attrs.get("coursCourant") or attrs.get("closingPrice")
	)
	status = (
		QuoteStatus.LIVE
		if price is not None and price > 0
		else QuoteStatus.STALE
	)
	return MarketQuote(
		symbol=symbol,
		name=str(attrs.get("libelleFR") or symbol),
		provider="cse_proxy",
		currency="MAD",
		price=price,
		prev_close=parse_float(attrs.get("coursClotureVeille")),
		open_price=parse_float(attrs.get("openingPrice")),
		day_high=parse_float(attrs.get("highPrice")),
		day_low=parse_float(attrs.get("lowPrice")),
		volume=parse_int(attrs.get("cumulTitresEchanges")),
		turnover=parse_float(attrs.get("cumulVolumeEchange")),
		change_pct=parse_float(attrs.get("variation")),
		quote_time=str(attrs.get("created") or ""),
		fetched_at=now_ts,
		status=status,
	)


class CasablancaProxyProvider:
	"""Secondary official Casablanca Bourse JSON proxy provider.

	Note: Direct access may be WAF or geo-restricted on non-Moroccan
	networks; configure Medias24 as primary and use this as a fallback.

	Attributes:
		timeout: Request timeout in seconds.
	"""

	def __init__(self, timeout: float = 10.0) -> None:
		"""Initialize the Casablanca Bourse proxy provider.

		Args:
			timeout: HTTP socket timeout in seconds.
		"""
		self.timeout = timeout

	def fetch_quote(self, symbol: str) -> MarketQuote:
		"""Query Casablanca Bourse instrument_history for last quote.

		Args:
			symbol: Moroccan ISIN or exchange ticker.

		Returns:
			Normalized MarketQuote.

		Raises:
			ProviderError: When endpoint is unreachable or empty.
		"""
		now_ts = time.time()
		clean = symbol.upper().removeprefix("CSE:").strip()
		params = urllib.parse.urlencode(
			{
				"page[limit]": "1",
				"sort[date-seance][path]": "created",
				"sort[date-seance][direction]": "DESC",
				"filter[symbol.isin]": clean,
			}
		)
		url = f"{CSE_PROXY_BASE}?{params}"
		data = fetch_json(url, "cse_proxy", timeout=self.timeout)
		rows = data.get("data") if isinstance(data, dict) else None
		if not isinstance(rows, list) or not rows:
			return MarketQuote(
				symbol=clean,
				name=clean,
				provider="cse_proxy",
				currency="MAD",
				price=None,
				fetched_at=now_ts,
				status=QuoteStatus.PRE_LISTING,
			)
		return _parse_cse_row(clean, rows[0], now_ts)
