"""Alert event models and persistent watcher state dataclass."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class AlertSeverity(str, Enum):
	"""Urgency level mapped onto push notification priorities.

	Attributes:
		INFO: Informational update or feed recovery notice.
		WARNING: Early warning (pullback, stall, or breakeven).
		HIGH: Actionable exit checkpoint rung hit.
		CRITICAL: Urgent risk action (stop, runner exit, break).
	"""

	INFO = "INFO"
	WARNING = "WARNING"
	HIGH = "HIGH"
	CRITICAL = "CRITICAL"


@dataclass(frozen=True)
class AlertEvent:
	"""Structured alert emitted by the engine, guards, or health monitor.

	Attributes:
		key: Stable deduplication key stored in local state.
		category: Alert domain (GRADIENT, TRAILING, RISK, HEALTH).
		severity: AlertSeverity controlling push priority and tags.
		title: Short notification headline.
		body: Multi-line actionable message for mobile push alerts.
		one_time: If True, never re-fire once recorded in state.
		daily_scoped: If True, key clears on new trading session date.
		metadata: Optional structured details for logs or tests.
	"""

	key: str
	category: str
	severity: AlertSeverity
	title: str
	body: str
	one_time: bool = True
	daily_scoped: bool = False
	metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class WatcherState:
	"""Mutable watcher state persisted atomically to local JSON.

	Attributes:
		profile_name: Name of the profile owning this state file.
		symbol: Instrument symbol or ISIN being tracked.
		session_date: Active local trading date in YYYY-MM-DD format.
		session_high: Highest price recorded for the active session.
		all_time_high: Highest price seen across sessions while open.
		last_price: Most recently observed live price.
		last_volume: Most recently observed cumulative session volume.
		last_quote_time: Last provider quote timestamp string.
		ceiling_touched: True if price reached daily ceiling.
		pre_listing_notified: True once pre-listing status was logged.
		triggered_permanent: Alert keys that fire once across all days.
		triggered_daily: Alert keys that reset each new trading day.
		consecutive_errors: Count of back-to-back provider failures.
		last_ok_ts: UTC epoch of the last successful live poll.
		last_change_ts: UTC epoch of last quote field change.
		last_health_alert_ts: UTC epoch of last health alert.
		feed_unhealthy: True while a stall/error state is active.
	"""

	profile_name: str
	symbol: str
	session_date: str = ""
	session_high: float = 0.0
	all_time_high: float = 0.0
	last_price: float | None = None
	last_volume: int = 0
	last_quote_time: str = ""
	ceiling_touched: bool = False
	pre_listing_notified: bool = False
	triggered_permanent: list[str] = field(default_factory=list)
	triggered_daily: list[str] = field(default_factory=list)
	consecutive_errors: int = 0
	last_ok_ts: float = 0.0
	last_change_ts: float = 0.0
	last_health_alert_ts: float = 0.0
	feed_unhealthy: bool = False

	def has_triggered(self, key: str) -> bool:
		"""Return True if an alert key was already emitted.

		Args:
			key: Unique alert deduplication identifier.

		Returns:
			True when key is in permanent or daily triggered sets.
		"""
		return (
			key in self.triggered_permanent
			or key in self.triggered_daily
		)

	def mark_triggered(self, key: str, daily_scoped: bool = False) -> None:
		"""Record an alert key as fired to prevent duplicate spam.

		Args:
			key: Unique alert deduplication identifier.
			daily_scoped: True for daily list, else permanent.
		"""
		target = (
			self.triggered_daily
			if daily_scoped
			else self.triggered_permanent
		)
		if key not in target:
			target.append(key)
