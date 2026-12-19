"""Configurable staged profit and price-gradient checkpoint evaluator."""

from __future__ import annotations

from indexify.engine.finance import ProfitBreakdown, compute_net_profit
from indexify.models.alerts import AlertEvent, AlertSeverity, WatcherState
from indexify.models.config import GradientRung, WatchProfile
from indexify.models.market import MarketQuote


def _build_rung_body(
	profile: WatchProfile,
	quote: MarketQuote,
	rung: GradientRung,
	target_price: float,
	profit: ProfitBreakdown,
) -> str:
	"""Format an actionable alert message for a triggered gradient rung.

	Args:
		profile: Active watch profile.
		quote: Live market quote triggering the checkpoint.
		rung: Triggered GradientRung definition.
		target_price: Resolved numeric target price.
		profit: Computed ProfitBreakdown for this tranche.

	Returns:
		Multi-line alert body text.
	"""
	ccy = quote.currency or profile.currency
	lines = [
		f"Price: {quote.price:.2f} {ccy} "
		f"(Target: {target_price:.2f} {ccy})",
		f"Move vs entry: {profit.price_change_pct:+.2f}%",
	]
	if profit.shares > 0:
		lines.append(
			f"Action: SELL {profit.shares:,} shares ({rung.label})"
		)
		lines.append(
			f"Net profit (after fees/tax): "
			f"{profit.net_profit:+,.2f} {ccy} "
			f"({profit.net_return_pct:+.2f}%)"
		)
		lines.append(
			f"Gross: {profit.gross_proceeds:,.2f} {ccy} | "
			f"Fees: {profit.total_fees:,.2f} | "
			f"Tax: {profit.tax_amount:,.2f}"
		)
	else:
		lines.append(f"Checkpoint reached: {rung.label}")
	if rung.note:
		lines.append(f"Note: {rung.note}")
	if quote.volume > 0:
		lines.append(f"Session volume: {quote.volume:,}")
	return "\n".join(lines)


def evaluate_gradient(
	profile: WatchProfile,
	quote: MarketQuote,
	state: WatcherState,
) -> list[AlertEvent]:
	"""Evaluate all user-configured gradient rungs against the live quote.

	Each rung fires at most once across restarts. Multiple rungs crossed in
	a single gap-up tick are emitted in ascending target-price order.

	Args:
		profile: Active watch profile containing the input gradient.
		quote: Current live MarketQuote.
		state: Persistent WatcherState used for deduplication.

	Returns:
		List of newly triggered AlertEvent objects.
	"""
	if quote.price is None or quote.price <= 0 or not profile.gradient:
		return []
	resolved: list[tuple[float, GradientRung]] = []
	for rung in profile.gradient:
		target = rung.resolved_price(profile.entry_price)
		resolved.append((target, rung))
	resolved.sort(key=lambda pair: pair[0])
	events: list[AlertEvent] = []
	label_name = profile.display_name or quote.name or profile.symbol
	for target, rung in resolved:
		alert_key = f"gradient:{rung.rung_id}"
		if state.has_triggered(alert_key):
			continue
		if quote.price < target:
			continue
		shares = rung.resolved_shares(profile.total_shares)
		profit = compute_net_profit(
			entry_price=profile.entry_price,
			exit_price=quote.price,
			shares=shares,
			fees=profile.fees,
		)
		title = f"EXIT RUNG HIT | {label_name} @ {quote.price:.2f}"
		body = _build_rung_body(profile, quote, rung, target, profit)
		events.append(
			AlertEvent(
				key=alert_key,
				category="GRADIENT",
				severity=AlertSeverity.HIGH,
				title=title,
				body=body,
				one_time=True,
				daily_scoped=False,
				metadata={
					"rung_id": rung.rung_id,
					"target_price": target,
					"price": quote.price,
					"shares": shares,
					"net_profit": round(
						profit.net_profit, 2
					),
				},
			)
		)
	return events
