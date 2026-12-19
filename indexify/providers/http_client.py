"""Pure-stdlib JSON HTTP helpers and locale-safe number parsers."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from indexify.models.market import ProviderError

USER_AGENT = (
	"Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 "
	"(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
)


def default_headers() -> dict[str, str]:
	"""Build browser-like HTTP headers accepted by market JSON feeds.

	Returns:
		Dictionary of standard HTTP request headers.
	"""
	return {
		"User-Agent": USER_AGENT,
		"Accept": "application/json, text/plain, */*",
		"Accept-Language": "fr-FR,fr;q=0.9,en-US;q=0.8,en;q=0.7",
		"Cache-Control": "no-cache",
	}


def fetch_json(
	url: str,
	provider: str,
	timeout: float = 10.0,
	extra_headers: dict[str, str] | None = None,
) -> Any:
	"""Perform an HTTP GET request and decode the JSON response body.

	Args:
		url: Target HTTP or HTTPS URL.
		provider: Provider label for ProviderError objects.
		timeout: Socket timeout in seconds.
		extra_headers: Optional additional request headers.

	Returns:
		Decoded JSON structure (dict or list).

	Raises:
		ProviderError: On HTTP error, network failure, or invalid JSON.
	"""
	headers = default_headers()
	if extra_headers:
		headers.update(extra_headers)
	req = urllib.request.Request(url, headers=headers)
	try:
		with urllib.request.urlopen(req, timeout=timeout) as resp:
			raw = resp.read().decode("utf-8", errors="replace")
	except urllib.error.HTTPError as exc:
		blocked = exc.code in (403, 429, 503)
		msg = f"{provider} HTTP {exc.code} for {url}"
		raise ProviderError(
			msg,
			provider=provider,
			status_code=exc.code,
			blocked=blocked,
		) from exc
	except Exception as exc:
		msg = f"{provider} request error: {exc}"
		raise ProviderError(msg, provider=provider) from exc
	try:
		return json.loads(raw)
	except json.JSONDecodeError as exc:
		msg = f"{provider} returned non-JSON payload"
		raise ProviderError(msg, provider=provider) from exc


def parse_float(value: Any) -> float | None:
	"""Parse standard or French-formatted numbers into a float.

	Handles spaces as thousand separators and commas as decimal points
	(for example ``"17 000,50"`` -> ``17000.5``).

	Args:
		value: Raw numeric value or string from a JSON payload.

	Returns:
		Parsed float value, or None if missing or non-numeric.
	"""
	if value is None or isinstance(value, bool):
		return None
	if isinstance(value, (int, float)):
		return float(value)
	text = str(value).strip().replace("\u00a0", "").replace(" ", "")
	if not text or text in ("-", "--", "N/A", "null", "None"):
		return None
	if "," in text and "." in text:
		text = text.replace(",", "")
	elif "," in text:
		text = text.replace(",", ".")
	try:
		return float(text)
	except ValueError:
		return None


def parse_int(value: Any) -> int:
	"""Parse standard or French-formatted numbers into a non-negative int.

	Args:
		value: Raw integer/float/string volume or share count.

	Returns:
		Parsed integer, defaulting to 0 when unparseable.
	"""
	parsed = parse_float(value)
	if parsed is None or parsed < 0:
		return 0
	return int(round(parsed))
