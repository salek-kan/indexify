"""Medias24 Casablanca Stock Exchange provider (ISIN, stocks, MASI)."""

from __future__ import annotations

import time
import urllib.parse
from typing import Any

from indexify.models.market import MarketQuote, ProviderError, QuoteStatus
from indexify.providers.http_client import fetch_json, parse_float, parse_int

MEDIAS24_API = "https://medias24.com/content/api"
MASI_ALIASES = frozenset({"MASI", "INDICE MASI", "CSE:MASI", "^MASI"})


def _parse_stock_payload(
	symbol: str,
	item: dict[str, Any],
	now_ts: float,
) -> MarketQuote:
	"""Convert a Medias24 JSON item into a normalized MarketQuote.

	Args:
		symbol: Requested symbol or ISIN.
		item: Single result object from Medias24 JSON API.
		now_ts: Current UTC epoch timestamp.

	Returns:
		Normalized MarketQuote populated from the Medias24 record.
	"""
	price = parse_float(item.get("cours"))
	name = str(item.get("name_2") or item.get("name") or symbol).strip()
	status = (
		QuoteStatus.LIVE
		if price is not None and price > 0
		else QuoteStatus.STALE
	)
	return MarketQuote(
		symbol=str(item.get("ISIN") or symbol).strip() or symbol,
		name=name,
		provider="medias24",
		currency="MAD",
		price=price,
		prev_close=parse_float(item.get("cloture")),
		open_price=parse_float(item.get("ouverture")),
		day_high=parse_float(item.get("max")),
		day_low=parse_float(item.get("min")),
		volume=parse_int(item.get("volumeTitre")),
		turnover=parse_float(item.get("volume")),
		change_pct=parse_float(item.get("variation")),
		quote_time=str(
			item.get("cotation") or item.get("datetime") or ""
		),
		fetched_at=now_ts,
		status=status,
	)


def _match_stock_record(
	symbol: str,
	records: list[dict[str, Any]],
) -> dict[str, Any] | None:
	"""Find a stock record in getAllStocks by ISIN, name, or slug.

	Args:
		symbol: Target ISIN, company name, or slug.
		records: List of stock objects returned by getAllStocks.

	Returns:
		Matching record dictionary, or None if not yet listed.
	"""
	needle = symbol.upper().removeprefix("CSE:").strip()
	for row in records:
		isin = str(row.get("ISIN", "")).upper().strip()
		if isin and isin == needle:
			return row
	for row in records:
		candidates = (
			str(row.get("name", "")).upper(),
			str(row.get("name_2", "")).upper(),
			str(row.get("slug", "")).upper(),
		)
		if any(needle == c or needle in c for c in candidates if c):
			return row
	return None


class Medias24Provider:
	"""Fast, Day-1-ready Casablanca Stock Exchange JSON provider.

	Queries Medias24 directly by ISIN via ``getStockInfo``, falls back to
	``getAllStocks`` for name/slug lookup or listing-day discovery, and
	supports the flagship ``MASI`` index via ``getMasiInfo``.

	Attributes:
		timeout: Request timeout in seconds.
	"""

	def __init__(self, timeout: float = 10.0) -> None:
		"""Initialize the Medias24 provider.

		Args:
			timeout: HTTP socket timeout in seconds.
		"""
		self.timeout = timeout

	def _fetch_masi(self, symbol: str, now_ts: float) -> MarketQuote:
		"""Fetch the live Casablanca MASI index via getMasiInfo.

		Args:
			symbol: Original symbol requested by caller.
			now_ts: Current UTC epoch timestamp.

		Returns:
			Normalized MarketQuote for the MASI index.

		Raises:
			ProviderError: When Medias24 returns empty MASI data.
		"""
		url = f"{MEDIAS24_API}?method=getMasiInfo&format=json"
		payload = fetch_json(url, "medias24", timeout=self.timeout)
		res = (
			payload.get("result")
			if isinstance(payload, dict)
			else None
		)
		if not isinstance(res, dict):
			raise ProviderError(
				"medias24 getMasiInfo empty",
				provider="medias24",
			)
		quote = _parse_stock_payload(symbol, res, now_ts)
		return MarketQuote(
			symbol="MASI",
			name="INDICE MASI",
			provider="medias24",
			currency="PTS",
			price=quote.price,
			prev_close=quote.prev_close,
			open_price=quote.open_price,
			day_high=quote.day_high,
			day_low=quote.day_low,
			volume=quote.volume,
			turnover=quote.turnover,
			change_pct=quote.change_pct,
			quote_time=quote.quote_time,
			fetched_at=now_ts,
			status=quote.status,
		)

	def fetch_quote(self, symbol: str) -> MarketQuote:
		"""Fetch live quote for CSE ISIN, stock name, or MASI.

		Args:
			symbol: Moroccan ISIN (e.g. MA0000012924), stock name,
				or MASI.

		Returns:
			Normalized MarketQuote (PRE_LISTING if IPO inactive).
		"""
		now_ts = time.time()
		clean = symbol.upper().removeprefix("CSE:").strip()
		if clean in MASI_ALIASES:
			return self._fetch_masi(clean, now_ts)
		if clean.startswith("MA") and len(clean) == 12:
			params = {
				"method": "getStockInfo",
				"ISIN": clean,
				"format": "json",
			}
			q = urllib.parse.urlencode(params)
			url = f"{MEDIAS24_API}?{q}"
			data = fetch_json(
				url, "medias24", timeout=self.timeout
			)
			res = (
				data.get("result")
				if isinstance(data, dict)
				else None
			)
			if isinstance(res, dict):
				return _parse_stock_payload(clean, res, now_ts)
		all_url = f"{MEDIAS24_API}?method=getAllStocks&format=json"
		all_data = fetch_json(
			all_url, "medias24", timeout=self.timeout
		)
		rows = (
			all_data.get("result")
			if isinstance(all_data, dict)
			else None
		)
		if isinstance(rows, list):
			hit = _match_stock_record(clean, rows)
			if hit is not None:
				return _parse_stock_payload(clean, hit, now_ts)
		return MarketQuote(
			symbol=clean,
			name=clean,
			provider="medias24",
			currency="MAD",
			price=None,
			fetched_at=now_ts,
			status=QuoteStatus.PRE_LISTING,
		)
