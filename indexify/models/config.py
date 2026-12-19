"""Configuration dataclasses for global instruments and exit rules."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class GradientRung:
	"""Single configurable profit or price checkpoint in an exit gradient.

	Attributes:
		rung_id: Unique key used for one-time state deduplication.
		label: Human-readable label shown in push notifications.
		target_price: Absolute trigger price (optional).
		target_pct: Percent gain above entry price (optional).
		sell_shares: Exact number of shares to exit at this rung.
		sell_pct: Percent of shares to exit if sell_shares unset.
		note: Optional operator instruction for this tranche.
	"""

	rung_id: str
	label: str
	target_price: float | None = None
	target_pct: float | None = None
	sell_shares: int | None = None
	sell_pct: float | None = None
	note: str = ""

	def resolved_price(self, entry_price: float) -> float:
		"""Compute the numeric trigger price for this rung.

		Args:
			entry_price: Position entry or reference price.

		Returns:
			Target price in quote currency.

		Raises:
			ValueError: If target_price and target_pct unset.
		"""
		if self.target_price is not None and self.target_price > 0:
			return self.target_price
		if self.target_pct is not None and entry_price > 0:
			return entry_price * (1.0 + self.target_pct / 100.0)
		raise ValueError(f"Rung {self.rung_id} needs price or pct.")

	def resolved_shares(self, total_shares: int) -> int:
		"""Compute how many shares this rung advises selling.

		Args:
			total_shares: Total shares held in the position.

		Returns:
			Non-negative integer share count for this tranche.
		"""
		if self.sell_shares is not None and self.sell_shares >= 0:
			return self.sell_shares
		if self.sell_pct is not None and total_shares > 0:
			raw = total_shares * self.sell_pct / 100.0
			return max(0, int(round(raw)))
		return 0


@dataclass(frozen=True)
class FeeTaxConfig:
	"""Transaction fee, VAT, and capital-gains tax parameters.

	Attributes:
		buy_fee_pct: Total buy commission rate as a percentage.
		sell_fee_pct: Total sell commission rate as a percentage.
		vat_on_fees_pct: VAT rate applied on top of brokerage fees.
		capital_gains_tax_pct: Tax rate on positive capital gains.
	"""

	buy_fee_pct: float = 0.60
	sell_fee_pct: float = 0.60
	vat_on_fees_pct: float = 10.0
	capital_gains_tax_pct: float = 15.0


@dataclass(frozen=True)
class TrailingConfig:
	"""Dynamic rolling peak and overshoot pullback protection settings.

	Attributes:
		enabled: Whether trailing peak protection is active.
		activation_price: Price threshold above which runner arms.
		warn_pullback_pct: Early pullback warning threshold from peak.
		exit_pullback_pct: Hard runner exit threshold from peak.
		runner_shares: Explicit shares reserved for runner.
		runner_pct: Percent of total shares if runner_shares is None.
	"""

	enabled: bool = True
	activation_price: float = 400.0
	warn_pullback_pct: float = 3.0
	exit_pullback_pct: float = 5.0
	runner_shares: int | None = None
	runner_pct: float = 20.0


@dataclass(frozen=True)
class RiskConfig:
	"""Flipper-break, float turnover, daily limit, and stop-loss settings.

	Attributes:
		float_shares: Tradeable public float used for volume % checks.
		float_milestones_pct: Cumulative float % alert levels.
		daily_limit_pct: Static daily upper/lower band percentage.
		ceiling_touch_tol_pct: Tolerance below ceiling to mark touched.
		ceiling_break_drop_pct: Drop below ceiling to flag a break.
		flipper_min_float_pct: Min float % for flipper alert.
		flipper_spike_shares: Single-poll share spike confirming break.
		breakeven_price: Explicit breakeven override (auto if None).
		breakeven_warn_pct: Alert when within this % above breakeven.
		hard_stop_price: Hard downside stop-loss trigger price.
	"""

	float_shares: int = 0
	float_milestones_pct: tuple[float, ...] = (5.0, 10.0, 20.0, 35.0)
	daily_limit_pct: float = 20.0
	ceiling_touch_tol_pct: float = 0.5
	ceiling_break_drop_pct: float = 1.5
	flipper_min_float_pct: float = 5.0
	flipper_spike_shares: int = 50000
	breakeven_price: float | None = None
	breakeven_warn_pct: float = 2.0
	hard_stop_price: float | None = None


@dataclass(frozen=True)
class ScheduleConfig:
	"""Exchange trading hours and polling cadence settings.

	Attributes:
		timezone: IANA timezone name (e.g. Africa/Casablanca).
		utc_offset_hours: Fallback UTC offset if no tzdata.
		open_time: Market open time in HH:MM format.
		close_time: Market close time in HH:MM format.
		pre_open_minutes: Minutes before open to start polling.
		post_close_minutes: Minutes after close to keep polling.
		trading_days: Weekday indices (0=Mon through 6=Sun).
		holidays: ISO dates (YYYY-MM-DD) when exchange is closed.
		always_open: If True, poll continuously without schedule.
		poll_interval_sec: Delay in seconds between active polls.
		off_hours_check_sec: Optional max sleep cap (0=until open).
	"""

	timezone: str = "Africa/Casablanca"
	utc_offset_hours: float = 1.0
	open_time: str = "09:00"
	close_time: str = "15:30"
	pre_open_minutes: int = 0
	post_close_minutes: int = 0
	trading_days: tuple[int, ...] = (0, 1, 2, 3, 4)
	holidays: tuple[str, ...] = ()
	always_open: bool = False
	poll_interval_sec: float = 15.0
	off_hours_check_sec: float = 0.0


@dataclass(frozen=True)
class NotifyConfig:
	"""Notification channel credentials and health watchdog thresholds.

	Attributes:
		channels: Enabled channels (console, ntfy, telegram, termux).
		ntfy_url: Base ntfy server URL.
		ntfy_topic: Topic name subscribed on the Android ntfy app.
		ntfy_token: Optional bearer token for private ntfy topics.
		telegram_token: Optional Telegram Bot API token.
		telegram_chat_id: Optional Telegram destination chat ID.
		stall_timeout_sec: Seconds without fresh data before warning.
		max_consecutive_errors: Errors before sending feed-down alert.
		health_cooldown_sec: Minimum seconds between health reminders.
	"""

	channels: tuple[str, ...] = ("console",)
	ntfy_url: str = "https://ntfy.sh"
	ntfy_topic: str = ""
	ntfy_token: str = ""
	telegram_token: str = ""
	telegram_chat_id: str = ""
	stall_timeout_sec: float = 240.0
	max_consecutive_errors: int = 3
	health_cooldown_sec: float = 300.0


@dataclass(frozen=True)
class WatchProfile:
	"""Complete user-supplied watch profile for any stock or index.

	Attributes:
		profile_name: Short identifier for logs and state files.
		symbol: Primary symbol, ISIN, or index code to monitor.
		display_name: Friendly label for alert titles.
		provider: auto, medias24, yahoo, cse_proxy, or replay.
		fallback_providers: Backup providers on failure.
		currency: Expected currency code (MAD, USD, EUR, etc.).
		entry_price: Entry or baseline reference price.
		reference_price: Optional daily reference override.
		total_shares: Share count held (0 for index watching).
		state_path: Path to local JSON persistence file.
		gradient: Ordered list of exit/price checkpoints.
		fees: Brokerage, VAT, and capital-gains tax settings.
		trailing: Overshoot trailing peak settings.
		risk: Flipper-break, daily limit, and stop settings.
		schedule: Exchange timezone and polling cadence settings.
		notify: Alert channels and feed health parameters.
	"""

	profile_name: str
	symbol: str
	display_name: str = ""
	provider: str = "auto"
	fallback_providers: tuple[str, ...] = ()
	currency: str = "MAD"
	entry_price: float = 0.0
	reference_price: float | None = None
	total_shares: int = 0
	state_path: str = "state/watcher_state.json"
	gradient: tuple[GradientRung, ...] = ()
	fees: FeeTaxConfig = field(default_factory=FeeTaxConfig)
	trailing: TrailingConfig = field(default_factory=TrailingConfig)
	risk: RiskConfig = field(default_factory=RiskConfig)
	schedule: ScheduleConfig = field(default_factory=ScheduleConfig)
	notify: NotifyConfig = field(default_factory=NotifyConfig)
