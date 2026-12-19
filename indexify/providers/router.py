"""Automatic provider routing and multi-provider fallback chain."""

from __future__ import annotations

from typing import Protocol

from indexify.models.market import MarketQuote, ProviderError
from indexify.providers.cse_proxy import CasablancaProxyProvider
from indexify.providers.medias24 import MASI_ALIASES, Medias24Provider
from indexify.providers.yahoo import YahooFinanceProvider


class MarketProvider(Protocol):
	"""Structural protocol implemented by every market data provider."""

	def fetch_quote(self, symbol: str) -> MarketQuote:
		"""Fetch a normalized MarketQuote for the given symbol.

		Args:
			symbol: Instrument ISIN, ticker, or index code.

		Returns:
			Normalized MarketQuote snapshot.
		"""


def detect_provider_name(symbol: str) -> str:
	"""Infer the primary provider for a symbol or ISIN automatically.

	Routes Moroccan ISINs (``MA...``), ``MASI``, and ``CSE:`` prefixed
	symbols to ``medias24`` and all other global indices/tickers to
	``yahoo``.

	Args:
		symbol: User-supplied instrument symbol or ISIN.

	Returns:
		Provider identifier string (``medias24`` or ``yahoo``).
	"""
	upper = symbol.upper().strip()
	if upper in MASI_ALIASES or upper.startswith("CSE:"):
		return "medias24"
	if upper.startswith("MA") and len(upper) == 12:
		return "medias24"
	return "yahoo"


def build_single_provider(name: str, timeout: float = 10.0) -> MarketProvider:
	"""Instantiate one concrete provider adapter by name.

	Args:
		name: Provider name (medias24, yahoo, or cse_proxy).
		timeout: Socket timeout in seconds.

	Returns:
		Concrete MarketProvider instance.

	Raises:
		ValueError: If the requested provider name is unsupported.
	"""
	key = name.lower().strip()
	if key == "medias24":
		return Medias24Provider(timeout=timeout)
	if key == "yahoo":
		return YahooFinanceProvider(timeout=timeout)
	if key == "cse_proxy":
		return CasablancaProxyProvider(timeout=timeout)
	raise ValueError(f"Unsupported provider: {name}")


class FallbackProvider:
	"""Tries an ordered list of providers until one returns a quote.

	Attributes:
		providers: Ordered tuple of (name, provider) pairs.
	"""

	def __init__(
		self,
		symbol: str,
		primary: str = "auto",
		fallbacks: tuple[str, ...] = (),
		timeout: float = 10.0,
	) -> None:
		"""Initialize a FallbackProvider with auto-routing support.

		Args:
			symbol: Target symbol used when primary is auto.
			primary: Primary provider name or auto.
			fallbacks: Backup provider names to try on failure.
			timeout: Socket timeout in seconds per provider call.
		"""
		first = (
			detect_provider_name(symbol)
			if primary.lower().strip() == "auto"
			else primary.lower().strip()
		)
		ordered: list[str] = [first]
		for name in fallbacks:
			clean = name.lower().strip()
			if clean and clean not in ordered:
				ordered.append(clean)
		self.providers = tuple(
			(name, build_single_provider(name, timeout=timeout))
			for name in ordered
		)

	def fetch_quote(self, symbol: str) -> MarketQuote:
		"""Fetch a quote from the first healthy provider in the chain.

		Args:
			symbol: Instrument ISIN, ticker, or index symbol.

		Returns:
			Normalized MarketQuote from the succeeding provider.

		Raises:
			ProviderError: When every configured provider fails.
		"""
		last_error: ProviderError | None = None
		for _, provider in self.providers:
			try:
				return provider.fetch_quote(symbol)
			except ProviderError as exc:
				last_error = exc
		raise last_error or ProviderError(
			f"All providers failed for {symbol}", provider="router"
		)
