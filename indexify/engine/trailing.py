"""Dynamic rolling peak tracker and overshoot pullback exit engine."""

from __future__ import annotations

from indexify.engine.finance import compute_net_profit
from indexify.models.alerts import AlertEvent, AlertSeverity, WatcherState
from indexify.models.config import TrailingConfig, WatchProfile
from indexify.models.market import MarketQuote


def update_session_high(quote: MarketQuote, state: WatcherState) -> float:
	"""Update rolling session_high and all_time_high from a live quote.

	Args:
		quote: Current live MarketQuote.
		state: Mutable WatcherState updated in place.

	Returns:
		Updated rolling session_high price.
	"""
	candidates = [state.session_high]
	if quote.price is not None and quote.price > 0:
		candidates.append(quote.price)
	if quote.day_high is not None and quote.day_high > 0:
		candidates.append(quote.day_high)
	state.session_high = max(candidates)
	state.all_time_high = max(state.all_time_high, state.session_high)
	return state.session_high


def resolve_runner_shares(
	trailing: TrailingConfig,
	total_shares: int,
) -> int:
	"""Resolve share count assigned to the overshoot runner tranche.

	Args:
		trailing: Trailing peak configuration.
		total_shares: Total position size held.

	Returns:
		Runner tranche share count (0 when watching an index).
	"""
	if trailing.runner_shares is not None and trailing.runner_shares >= 0:
		return trailing.runner_shares
	if total_shares <= 0 or trailing.runner_pct <= 0:
		return 0
	raw = total_shares * trailing.runner_pct / 100.0
	return max(0, int(round(raw)))


def _format_pullback_body(
	profile: WatchProfile,
	quote: MarketQuote,
	peak: float,
	pullback_pct: float,
	threshold_pct: float,
	is_exit: bool,
) -> str:
	"""Build a concise mobile notification for a trailing peak pullback.

	Args:
		profile: Active watch profile.
		quote: Live quote below the rolling peak.
		peak: Recorded rolling session_high peak.
		pullback_pct: Current percentage pullback from peak.
		threshold_pct: Configured trigger threshold percentage.
		is_exit: True for final runner exit, False for warning.

	Returns:
		Formatted alert body string.
	"""
	ccy = quote.currency or profile.currency
	shares = resolve_runner_shares(profile.trailing, profile.total_shares)
	profit = compute_net_profit(
		entry_price=profile.entry_price,
		exit_price=quote.price or 0.0,
		shares=shares,
		fees=profile.fees,
	)
	lines = [
		f"Price: {quote.price:.2f} {ccy} | Peak: {peak:.2f} {ccy}",
		f"Pullback from peak: -{pullback_pct:.2f}% "
		f"(Trigger: -{threshold_pct:.2f}%)",
	]
	if shares > 0:
		verb = "SELL RUNNER" if is_exit else "PREPARE RUNNER EXIT"
		lines.append(f"Action: {verb} ({shares:,} shares)")
		lines.append(
			f"Net profit (after fees/tax): "
			f"{profit.net_profit:+,.2f} {ccy} "
			f"({profit.net_return_pct:+.2f}%)"
		)
	return "\n".join(lines)


def _make_arm_event(
	profile: WatchProfile,
	label: str,
	ccy: str,
	peak: float,
) -> AlertEvent:
	"""Create the one-time runner-armed informational alert.

	Args:
		profile: Active watch profile.
		label: Display label for the watched asset.
		ccy: Quote currency code.
		peak: Recorded rolling peak price.

	Returns:
		AlertEvent indicating overshoot mode is armed.
	"""
	cfg = profile.trailing
	title = f"RUNNER ARMED | {label} > {cfg.activation_price:.2f}"
	body = (
		f"Overshoot zone active above "
		f"{cfg.activation_price:.2f} {ccy}.\n"
		f"Current peak: {peak:.2f} {ccy}. "
		f"Warn -{cfg.warn_pullback_pct:.1f}% / "
		f"Exit -{cfg.exit_pullback_pct:.1f}%."
	)
	return AlertEvent(
		key="trailing:armed",
		category="TRAILING",
		severity=AlertSeverity.INFO,
		title=title,
		body=body,
		one_time=True,
		daily_scoped=False,
	)


def evaluate_trailing(
	profile: WatchProfile,
	quote: MarketQuote,
	state: WatcherState,
) -> list[AlertEvent]:
	"""Evaluate overshoot arming and rolling-peak pullback alerts.

	Args:
		profile: Active watch profile with trailing configuration.
		quote: Current live MarketQuote.
		state: Mutable WatcherState containing rolling session_high.

	Returns:
		List of trailing-peak AlertEvent objects triggered on tick.
	"""
	cfg = profile.trailing
	if not cfg.enabled or quote.price is None or quote.price <= 0:
		return []
	peak = update_session_high(quote, state)
	if peak < cfg.activation_price:
		return []
	label = profile.display_name or quote.name or profile.symbol
	ccy = quote.currency or profile.currency
	events: list[AlertEvent] = []
	if not state.has_triggered("trailing:armed"):
		events.append(_make_arm_event(profile, label, ccy, peak))
	drop = ((peak - quote.price) / peak) * 100.0 if peak > 0 else 0.0
	if drop >= cfg.exit_pullback_pct and not state.has_triggered(
		"trailing:exit"
	):
		body = _format_pullback_body(
			profile, quote, peak, drop, cfg.exit_pullback_pct, True
		)
		events.append(
			AlertEvent(
				key="trailing:exit",
				category="TRAILING",
				severity=AlertSeverity.CRITICAL,
				title=f"RUNNER EXIT | {label} -{drop:.2f}%",
				body=body,
				one_time=True,
				daily_scoped=False,
			)
		)
	elif drop >= cfg.warn_pullback_pct and not state.has_triggered(
		"trailing:warn"
	):
		body = _format_pullback_body(
			profile, quote, peak, drop,
			cfg.warn_pullback_pct, False,
		)
		events.append(
			AlertEvent(
				key="trailing:warn",
				category="TRAILING",
				severity=AlertSeverity.WARNING,
				title=f"PULLBACK | {label} -{drop:.2f}%",
				body=body,
				one_time=True,
				daily_scoped=True,
			)
		)
	return events
