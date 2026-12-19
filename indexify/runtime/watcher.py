"""Core polling coordinator, single-tick pipeline, and continuous loop."""

from __future__ import annotations

import datetime
import signal
import threading
import time

from indexify.engine.gradient import evaluate_gradient
from indexify.engine.trailing import evaluate_trailing, update_session_high
from indexify.guards.downside import evaluate_downside_guards
from indexify.guards.limits import evaluate_limits_and_volume
from indexify.models.alerts import AlertEvent, AlertSeverity, WatcherState
from indexify.models.config import WatchProfile
from indexify.models.market import MarketQuote, QuoteStatus
from indexify.notify.dispatcher import dispatch_events
from indexify.providers.router import MarketProvider
from indexify.runtime.schedule import (
	exchange_now,
	is_market_active,
	seconds_until_open,
)
from indexify.state.health import (
	check_feed_stall,
	record_poll_error,
	record_poll_recovery,
)
from indexify.state.store import (
	load_state,
	record_quote_snapshot,
	rollover_session_if_needed,
	save_state,
)

_STOP_EVENT = threading.Event()


def _on_stop_signal(_signum: int, _frame: object) -> None:
	"""Wake and stop the watcher loop on SIGINT or SIGTERM.

	Args:
		_signum: POSIX signal number.
		_frame: Interrupted stack frame.
	"""
	_STOP_EVENT.set()


def evaluate_live_quote(
	profile: WatchProfile,
	quote: MarketQuote,
	state: WatcherState,
	now_ts: float,
) -> list[AlertEvent]:
	"""Run Layers 3-5 on a single live MarketQuote and update state.

	Args:
		profile: Active WatchProfile.
		quote: Newly fetched MarketQuote.
		state: Mutable WatcherState.
		now_ts: Current UTC epoch timestamp.

	Returns:
		Ordered list of AlertEvent objects to dispatch.
	"""
	events: list[AlertEvent] = []
	recovered = record_poll_recovery(profile, state, now_ts)
	if recovered is not None:
		events.append(recovered)
	if quote.status == QuoteStatus.PRE_LISTING:
		if not state.pre_listing_notified:
			state.pre_listing_notified = True
			label = profile.display_name or profile.symbol
			body = (
				f"{profile.symbol} not trading yet on "
				f"{quote.provider}. Polling active."
			)
			events.append(
				AlertEvent(
					key="status:pre_listing",
					category="HEALTH",
					severity=AlertSeverity.INFO,
					title=f"WAITING | {label}",
					body=body,
					one_time=True,
					daily_scoped=True,
				)
			)
		return events
	if quote.price is None or quote.price <= 0:
		stall = check_feed_stall(profile, state, now_ts)
		if stall is not None:
			events.append(stall)
		return events
	update_session_high(quote, state)
	events.extend(evaluate_gradient(profile, quote, state))
	events.extend(evaluate_trailing(profile, quote, state))
	events.extend(evaluate_limits_and_volume(profile, quote, state))
	events.extend(evaluate_downside_guards(profile, quote, state))
	record_quote_snapshot(state, quote, now_ts)
	stall = check_feed_stall(profile, state, now_ts)
	if stall is not None:
		events.append(stall)
	for ev in events:
		if ev.one_time:
			state.mark_triggered(ev.key, ev.daily_scoped)
	return events


def format_heartbeat(
	profile: WatchProfile,
	quote: MarketQuote,
	state: WatcherState,
) -> str:
	"""Format a compact single-line status line for terminal logs.

	Args:
		profile: Active WatchProfile.
		quote: Latest MarketQuote.
		state: Current WatcherState.

	Returns:
		Single-line human-readable status summary.
	"""
	ccy = quote.currency or profile.currency
	if quote.status == QuoteStatus.PRE_LISTING or quote.price is None:
		return (
			f"[{quote.provider}] {profile.symbol} | "
			f"status={quote.status.value} | waiting"
		)
	if quote.change_pct is not None:
		chg = f"{quote.change_pct:+.2f}%"
	else:
		chg = "n/a"
	qt = quote.quote_time or "live"
	return (
		f"[{quote.provider}] {profile.symbol} | "
		f"{quote.price:.2f} {ccy} ({chg}) | "
		f"hi={state.session_high:.2f} | vol={quote.volume:,} | "
		f"qt={qt}"
	)


def run_single_poll(
	profile: WatchProfile,
	provider: MarketProvider,
	state: WatcherState,
	now_ts: float | None = None,
	dispatch: bool = True,
) -> tuple[MarketQuote | None, list[AlertEvent]]:
	"""Execute one full poll cycle with error handling and save.

	Args:
		profile: Active WatchProfile.
		provider: MarketProvider instance to query.
		state: Mutable WatcherState.
		now_ts: Optional UTC epoch timestamp override.
		dispatch: Send emitted alerts when True.

	Returns:
		Tuple of (MarketQuote or None, list of emitted AlertEvent).
	"""
	ts = now_ts if now_ts is not None else time.time()
	local_date = exchange_now(profile.schedule).strftime("%Y-%m-%d")
	rollover_session_if_needed(state, local_date)
	try:
		quote = provider.fetch_quote(profile.symbol)
	except Exception as exc:
		err_event = record_poll_error(profile, state, exc, ts)
		events = [err_event] if err_event is not None else []
		if dispatch and events:
			dispatch_events(events, profile.notify)
		save_state(profile.state_path, state)
		return None, events
	events = evaluate_live_quote(profile, quote, state, ts)
	if dispatch and events:
		dispatch_events(events, profile.notify)
	save_state(profile.state_path, state)
	return quote, events


def run_watch_loop(
	profile: WatchProfile,
	provider: MarketProvider,
	continuous: bool = False,
	max_polls: int = 0,
) -> None:
	"""Run the live watcher loop during market hours or 24/7.

	When ``continuous=True``, sleeps outside exchange hours and wakes
	automatically before the next open.

	Args:
		profile: Active WatchProfile.
		provider: MarketProvider instance.
		continuous: Sleep through off-hours and stay running 24/7.
		max_polls: Optional poll limit for testing (0 = unlimited).
	"""
	_STOP_EVENT.clear()
	signal.signal(signal.SIGINT, _on_stop_signal)
	if hasattr(signal, "SIGTERM"):
		signal.signal(signal.SIGTERM, _on_stop_signal)
	state = load_state(
		profile.state_path, profile.profile_name, profile.symbol
	)
	polls = 0
	sleeping = False
	while not _STOP_EVENT.is_set():
		if not is_market_active(profile.schedule):
			wait_s = seconds_until_open(profile.schedule)
			hrs = wait_s / 3600.0
			tz_name = profile.schedule.timezone
			next_dt = exchange_now(profile.schedule) + (
				datetime.timedelta(seconds=wait_s)
			)
			wake_txt = next_dt.strftime("%a %Y-%m-%d %H:%M")
			if not continuous:
				print(
					f"Market closed ({tz_name}). "
					f"Next open: {wake_txt} ({hrs:.2f}h). "
					"Use --continuous to wait.",
					flush=True,
				)
				return
			if not sleeping:
				print(
					f"[sleep] Closed ({tz_name}). "
					f"Zero API calls until {wake_txt} "
					f"({hrs:.2f}h).",
					flush=True,
				)
				sleeping = True
			cap = profile.schedule.off_hours_check_sec
			sleep_s = min(wait_s, cap) if cap > 0 else wait_s
			_STOP_EVENT.wait(timeout=max(1.0, sleep_s))
			continue
		if sleeping:
			print("[wake] Market open — polling live.", flush=True)
			sleeping = False
		quote, _ = run_single_poll(profile, provider, state)
		if quote is not None:
			line = format_heartbeat(profile, quote, state)
			print(line, flush=True)
		polls += 1
		if max_polls > 0 and polls >= max_polls:
			return
		interval = max(1.0, profile.schedule.poll_interval_sec)
		_STOP_EVENT.wait(timeout=interval)
