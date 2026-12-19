"""Daily static ceiling, float turnover, and flipper-break guards."""

from __future__ import annotations

from indexify.models.alerts import AlertEvent, AlertSeverity, WatcherState
from indexify.models.config import WatchProfile
from indexify.models.market import MarketQuote


def compute_daily_ceiling(
	profile: WatchProfile,
	quote: MarketQuote,
) -> float | None:
	"""Compute the static daily upper limit price from reference close.

	Args:
		profile: Active watch profile with daily_limit_pct setting.
		quote: Current live MarketQuote.

	Returns:
		Daily static ceiling price, or None when limit/ref unset.
	"""
	limit_pct = profile.risk.daily_limit_pct
	if limit_pct <= 0:
		return None
	ref = quote.effective_reference(
		profile.reference_price or profile.entry_price
	)
	if ref is None or ref <= 0:
		return None
	return ref * (1.0 + limit_pct / 100.0)


def float_turnover_pct(volume: int, float_shares: int) -> float:
	"""Compute cumulative session volume as a percentage of float.

	Args:
		volume: Cumulative shares traded in the active session.
		float_shares: Total tradeable public float shares.

	Returns:
		Turnover percentage of float (0.0 if float_shares <= 0).
	"""
	if volume <= 0 or float_shares <= 0:
		return 0.0
	return (volume / float_shares) * 100.0


def _check_float_milestones(
	profile: WatchProfile,
	quote: MarketQuote,
	state: WatcherState,
	turnover_pct: float,
) -> list[AlertEvent]:
	"""Emit alerts when cumulative volume crosses float % milestones.

	Args:
		profile: Active watch profile.
		quote: Current live MarketQuote.
		state: Persistent WatcherState.
		turnover_pct: Current cumulative volume percent of float.

	Returns:
		List of newly triggered float-turnover AlertEvent objects.
	"""
	if profile.risk.float_shares <= 0 or turnover_pct <= 0:
		return []
	label = profile.display_name or quote.name or profile.symbol
	ccy = quote.currency or profile.currency
	events: list[AlertEvent] = []
	for pct in sorted(profile.risk.float_milestones_pct):
		key = f"risk:float_{pct:g}"
		if turnover_pct < pct or state.has_triggered(key):
			continue
		body = (
			f"Price: {quote.price:.2f} {ccy}\n"
			f"Volume: {quote.volume:,} / "
			f"{profile.risk.float_shares:,} "
			f"({turnover_pct:.2f}% of float)"
		)
		events.append(
			AlertEvent(
				key=key,
				category="RISK",
				severity=AlertSeverity.WARNING,
				title=f"FLOAT VOLUME {pct:g}% | {label}",
				body=body,
				one_time=True,
				daily_scoped=True,
			)
		)
	return events


def _check_ceiling_break(
	profile: WatchProfile,
	quote: MarketQuote,
	state: WatcherState,
	ceiling: float,
	turnover_pct: float,
) -> list[AlertEvent]:
	"""Detect daily ceiling lock and heavy-volume flipper breaks.

	Args:
		profile: Active watch profile.
		quote: Current live MarketQuote.
		state: Mutable WatcherState tracking ceiling_touched/volume.
		ceiling: Static daily upper limit price.
		turnover_pct: Cumulative volume percentage of public float.

	Returns:
		List of ceiling-lock or flipper-break AlertEvent objects.
	"""
	risk = profile.risk
	price = quote.price or 0.0
	label = profile.display_name or quote.name or profile.symbol
	ccy = quote.currency or profile.currency
	touch_lvl = ceiling * (1.0 - risk.ceiling_touch_tol_pct / 100.0)
	break_lvl = ceiling * (1.0 - risk.ceiling_break_drop_pct / 100.0)
	events: list[AlertEvent] = []
	high_seen = max(price, quote.day_high or 0.0, state.session_high)
	if high_seen >= touch_lvl:
		state.ceiling_touched = True
		if not state.has_triggered("risk:ceiling_touch"):
			body = (
				f"Static +{risk.daily_limit_pct:g}% ceiling: "
				f"{ceiling:.2f} {ccy}\n"
				f"Volume: {quote.volume:,} "
				f"({turnover_pct:.2f}% of float)"
			)
			title = f"CEILING HIT | {label} @ {price:.2f}"
			events.append(
				AlertEvent(
					key="risk:ceiling_touch",
					category="RISK",
					severity=AlertSeverity.INFO,
					title=title,
					body=body,
					one_time=True,
					daily_scoped=True,
				)
			)
	delta_vol = max(0, quote.volume - state.last_volume)
	heavy = (
		turnover_pct >= risk.flipper_min_float_pct
		or delta_vol >= risk.flipper_spike_shares
	)
	should_flag = (
		state.ceiling_touched
		and price <= break_lvl
		and heavy
		and not state.has_triggered("risk:flipper_break")
	)
	if should_flag:
		drop_pct = ((ceiling - price) / ceiling) * 100.0
		body = (
			f"Price broke -{drop_pct:.2f}% below "
			f"{ceiling:.2f} {ccy} ceiling on heavy volume!\n"
			f"Vol: {quote.volume:,} ({turnover_pct:.2f}% float) | "
			f"Tick delta: +{delta_vol:,}"
		)
		events.append(
			AlertEvent(
				key="risk:flipper_break",
				category="RISK",
				severity=AlertSeverity.CRITICAL,
				title=f"FLIPPER BREAK | {label} @ {price:.2f}",
				body=body,
				one_time=True,
				daily_scoped=True,
			)
		)
	return events


def evaluate_limits_and_volume(
	profile: WatchProfile,
	quote: MarketQuote,
	state: WatcherState,
) -> list[AlertEvent]:
	"""Run float-turnover and daily ceiling flipper-break checks.

	Args:
		profile: Active watch profile.
		quote: Current live MarketQuote.
		state: Mutable WatcherState.

	Returns:
		Combined list of risk AlertEvent objects for this tick.
	"""
	if quote.price is None or quote.price <= 0:
		return []
	turn = float_turnover_pct(quote.volume, profile.risk.float_shares)
	events = _check_float_milestones(profile, quote, state, turn)
	ceiling = compute_daily_ceiling(profile, quote)
	if ceiling is not None and ceiling > 0:
		brk = _check_ceiling_break(
			profile, quote, state, ceiling, turn
		)
		events.extend(brk)
	return events
