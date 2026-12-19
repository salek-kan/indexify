"""Breakeven proximity and hard downside stop-loss guards."""

from __future__ import annotations

from indexify.engine.finance import compute_breakeven_price
from indexify.models.alerts import AlertEvent, AlertSeverity, WatcherState
from indexify.models.config import WatchProfile
from indexify.models.market import MarketQuote


def resolve_breakeven_price(profile: WatchProfile) -> float | None:
	"""Return explicit breakeven override or compute it from entry/fees.

	Args:
		profile: Active watch profile.

	Returns:
		Breakeven price in quote currency, or None when entry unset.
	"""
	override = profile.risk.breakeven_price
	if override is not None and override > 0:
		return override
	if profile.entry_price > 0:
		return compute_breakeven_price(
			profile.entry_price, profile.fees
		)
	return None


def _make_downside_event(
	key: str,
	severity: AlertSeverity,
	title: str,
	body: str,
	daily_scoped: bool,
) -> AlertEvent:
	"""Construct a one-time downside safety AlertEvent.

	Args:
		key: Stable deduplication key.
		severity: Alert severity level.
		title: Short mobile push headline.
		body: Multi-line alert body text.
		daily_scoped: Whether key resets each new trading session.

	Returns:
		Configured AlertEvent instance.
	"""
	return AlertEvent(
		key=key,
		category="RISK",
		severity=severity,
		title=title,
		body=body,
		one_time=True,
		daily_scoped=daily_scoped,
	)


def evaluate_downside_guards(
	profile: WatchProfile,
	quote: MarketQuote,
	state: WatcherState,
) -> list[AlertEvent]:
	"""Check breakeven approach, breakeven breach, and hard stop-loss.

	Args:
		profile: Active watch profile with risk stop levels.
		quote: Current live MarketQuote.
		state: Persistent WatcherState for deduplication.

	Returns:
		List of newly triggered downside safety AlertEvent objects.
	"""
	if quote.price is None or quote.price <= 0:
		return []
	price = quote.price
	label = profile.display_name or quote.name or profile.symbol
	ccy = quote.currency or profile.currency
	events: list[AlertEvent] = []
	stop = profile.risk.hard_stop_price
	if (
		stop is not None
		and stop > 0
		and price <= stop
		and not state.has_triggered("risk:hard_stop")
	):
		body = (
			f"Price {price:.2f} {ccy} breached hard stop "
			f"{stop:.2f} {ccy}.\n"
			"Immediate risk review / exit required."
		)
		events.append(
			_make_downside_event(
				"risk:hard_stop",
				AlertSeverity.CRITICAL,
				f"HARD STOP | {label} @ {price:.2f}",
				body,
				False,
			)
		)
	be = resolve_breakeven_price(profile)
	if be is None or be <= 0:
		return events
	dropped_to_be = (
		state.session_high > be
		or (profile.entry_price > 0 and price < profile.entry_price)
	)
	if price <= be and dropped_to_be:
		if not state.has_triggered("risk:breakeven_hit"):
			body = (
				f"Price {price:.2f} {ccy} dropped to/below "
				f"breakeven ({be:.2f} {ccy}).\n"
				"Protect capital on remaining shares."
			)
			title = f"BREAKEVEN | {label} @ {price:.2f}"
			events.append(
				_make_downside_event(
					"risk:breakeven_hit",
					AlertSeverity.CRITICAL,
					title,
					body,
					True,
				)
			)
		return events
	band = be * (1.0 + profile.risk.breakeven_warn_pct / 100.0)
	if (
		price <= band
		and state.session_high > band
		and not state.has_triggered("risk:breakeven_near")
	):
		gap = ((price - be) / be) * 100.0
		body = (
			f"Price {price:.2f} {ccy} is only +{gap:.2f}% "
			f"above breakeven ({be:.2f} {ccy})."
		)
		events.append(
			_make_downside_event(
				"risk:breakeven_near",
				AlertSeverity.WARNING,
				f"NEAR BREAKEVEN | {label} @ {price:.2f}",
				body,
				True,
			)
		)
	return events
