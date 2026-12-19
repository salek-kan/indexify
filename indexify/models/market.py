"""Market quote models and provider error definitions."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class QuoteStatus(str, Enum):
	"""Lifecycle status of a fetched market quote.

	Attributes:
		LIVE: Active quote returned with a valid trade or index price.
		PRE_LISTING: Instrument not yet listed or trading (e.g. IPO).
		STALE: Provider responded without fresh price data.
	"""

	LIVE = "LIVE"
	PRE_LISTING = "PRE_LISTING"
	STALE = "STALE"


class ProviderError(RuntimeError):
	"""Raised when a market data provider fails or blocks a request.

	Attributes:
		provider: Name of the provider that failed.
		status_code: Optional HTTP status code on HTTP failure.
		blocked: True on rate-limiting or WAF block.
	"""

	def __init__(
		self,
		message: str,
		provider: str = "unknown",
		status_code: int | None = None,
		blocked: bool = False,
	) -> None:
		"""Initialize a ProviderError instance.

		Args:
			message: Human-readable error description.
			provider: Name of the failing provider.
			status_code: Optional HTTP status code.
			blocked: Whether the failure appears to be a block/429.
		"""
		super().__init__(message)
		self.provider = provider
		self.status_code = status_code
		self.blocked = blocked


@dataclass(frozen=True)
class MarketQuote:
	"""Normalized market snapshot returned by every data provider.

	Attributes:
		symbol: Requested symbol, ISIN, or index identifier.
		name: Human-readable instrument or index display name.
		provider: Source provider identifier.
		currency: Currency code such as MAD, USD, or EUR.
		price: Latest trade price or index level, if available.
		prev_close: Previous session closing price, if available.
		open_price: Current session opening price, if available.
		day_high: Intraday high reported by the feed, if available.
		day_low: Intraday low reported by the feed, if available.
		volume: Cumulative session share or contract volume.
		turnover: Cumulative session value traded, if available.
		change_pct: Intraday percent change, if available.
		quote_time: Provider-reported quote timestamp text.
		fetched_at: UTC epoch timestamp when the quote was fetched.
		status: QuoteStatus indicating live, pre-listing, or stale.
	"""

	symbol: str
	name: str
	provider: str
	currency: str
	price: float | None
	prev_close: float | None = None
	open_price: float | None = None
	day_high: float | None = None
	day_low: float | None = None
	volume: int = 0
	turnover: float | None = None
	change_pct: float | None = None
	quote_time: str = ""
	fetched_at: float = 0.0
	status: QuoteStatus = QuoteStatus.LIVE

	def effective_reference(self, fallback: float | None) -> float | None:
		"""Return previous close or an explicit fallback reference.

		Args:
			fallback: Reference price when feed omits close.

		Returns:
			Reference price for daily limit bands, or None.
		"""
		if self.prev_close is not None and self.prev_close > 0:
			return self.prev_close
		return fallback
