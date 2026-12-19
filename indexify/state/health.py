"""Feed stall, HTTP block, and consecutive-failure health watchdog."""

from __future__ import annotations

from indexify.models.alerts import AlertEvent, AlertSeverity, WatcherState
from indexify.models.config import WatchProfile
from indexify.models.market import ProviderError


def _cooldown_ready(
	state: WatcherState,
	cooldown_sec: float,
	now_ts: float,
) -> bool:
	"""Return True if enough time elapsed since the last health alert.

	Args:
		state: Current WatcherState.
		cooldown_sec: Minimum seconds between health alerts.
		now_ts: Current UTC epoch timestamp.

	Returns:
		True when a new health notification is allowed.
	"""
	return (now_ts - state.last_health_alert_ts) >= cooldown_sec


def record_poll_error(
	profile: WatchProfile,
	state: WatcherState,
	error: Exception,
	now_ts: float,
) -> AlertEvent | None:
	"""Track a polling error and emit a feed warning when threshold hits.

	Args:
		profile: Active watch profile.
		state: Mutable WatcherState updated with error counters.
		error: Exception raised by the provider.
		now_ts: Current UTC epoch timestamp.

	Returns:
		Health AlertEvent if warning threshold/cooldown met, else None.
	"""
	state.consecutive_errors += 1
	cfg = profile.notify
	blocked = isinstance(error, ProviderError) and error.blocked
	hit_limit = state.consecutive_errors >= cfg.max_consecutive_errors
	if not blocked and not hit_limit:
		return None
	if not _cooldown_ready(state, cfg.health_cooldown_sec, now_ts):
		return None
	state.feed_unhealthy = True
	state.last_health_alert_ts = now_ts
	label = profile.display_name or profile.symbol
	kind = "FEED BLOCKED" if blocked else "FEED ERROR"
	return AlertEvent(
		key=f"health:error:{int(now_ts)}",
		category="HEALTH",
		severity=AlertSeverity.WARNING,
		title=f"{kind} | {label}",
		body=(
			f"Consecutive failures: {state.consecutive_errors}\n"
			f"Provider: {profile.provider} | "
			f"Symbol: {profile.symbol}\n"
			f"Detail: {error}"
		),
		one_time=False,
	)


def record_poll_recovery(
	profile: WatchProfile,
	state: WatcherState,
	now_ts: float,
) -> AlertEvent | None:
	"""Clear error counters on a healthy poll and emit a recovery notice.

	Args:
		profile: Active watch profile.
		state: Mutable WatcherState.
		now_ts: Current UTC epoch timestamp.

	Returns:
		Recovery AlertEvent if the feed was previously unhealthy.
	"""
	was_unhealthy = state.feed_unhealthy
	state.consecutive_errors = 0
	state.feed_unhealthy = False
	if not was_unhealthy:
		return None
	state.last_health_alert_ts = now_ts
	label = profile.display_name or profile.symbol
	return AlertEvent(
		key=f"health:recovered:{int(now_ts)}",
		category="HEALTH",
		severity=AlertSeverity.INFO,
		title=f"FEED RECOVERED | {label}",
		body=(
			f"Live market data resumed for {profile.symbol} "
			f"via {profile.provider}."
		),
		one_time=False,
	)


def check_feed_stall(
	profile: WatchProfile,
	state: WatcherState,
	now_ts: float,
) -> AlertEvent | None:
	"""Detect a silent feed stall where quotes stop advancing in session.

	Args:
		profile: Active watch profile with stall_timeout_sec.
		state: Mutable WatcherState tracking last_change_ts.
		now_ts: Current UTC epoch timestamp.

	Returns:
		Stall warning AlertEvent if timeout exceeded, else None.
	"""
	timeout = profile.notify.stall_timeout_sec
	if timeout <= 0 or state.last_change_ts <= 0:
		return None
	elapsed = now_ts - state.last_change_ts
	if elapsed < timeout:
		return None
	cool = profile.notify.health_cooldown_sec
	if not _cooldown_ready(state, cool, now_ts):
		return None
	state.feed_unhealthy = True
	state.last_health_alert_ts = now_ts
	label = profile.display_name or profile.symbol
	mins = elapsed / 60.0
	return AlertEvent(
		key=f"health:stall:{int(now_ts)}",
		category="HEALTH",
		severity=AlertSeverity.WARNING,
		title=f"FEED STALLED ({mins:.1f}m) | {label}",
		body=(
			f"No price/volume/time change for {mins:.1f} min.\n"
			f"Last price: {state.last_price} | "
			f"Quote time: {state.last_quote_time or 'N/A'}"
		),
		one_time=False,
	)
