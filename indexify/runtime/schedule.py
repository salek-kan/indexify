"""Timezone-aware exchange trading schedule and continuous sleep math."""

from __future__ import annotations

import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from indexify.models.config import ScheduleConfig


def resolve_timezone(
	tz_name: str,
	fallback_offset_hours: float = 1.0,
) -> datetime.tzinfo:
	"""Resolve an IANA timezone name with a safe fixed-offset fallback.

	On Android Termux and Linux, system tzdata resolves ``ZoneInfo``
	directly. On Windows without ``tzdata``, falls back cleanly to the
	configured fixed UTC offset.

	Args:
		tz_name: IANA timezone name (e.g. ``Africa/Casablanca``).
		fallback_offset_hours: Offset from UTC if tzdata absent.

	Returns:
		A concrete ``datetime.tzinfo`` object.
	"""
	try:
		return ZoneInfo(tz_name)
	except (ZoneInfoNotFoundError, KeyError, ValueError):
		delta = datetime.timedelta(hours=fallback_offset_hours)
		return datetime.timezone(delta)


def parse_hhmm_minutes(hhmm: str) -> int:
	"""Convert an ``HH:MM`` clock string into minutes since midnight.

	Args:
		hhmm: Time string in 24-hour ``HH:MM`` format.

	Returns:
		Total minutes from midnight (0 to 1439).

	Raises:
		ValueError: If the format or range is invalid.
	"""
	parts = hhmm.strip().split(":")
	if len(parts) != 2:
		raise ValueError(f"Expected HH:MM time, got: {hhmm}")
	hour, minute = int(parts[0]), int(parts[1])
	if not (0 <= hour <= 23 and 0 <= minute <= 59):
		raise ValueError(f"Clock time out of range: {hhmm}")
	return hour * 60 + minute


def exchange_now(
	cfg: ScheduleConfig,
	now_utc: datetime.datetime | None = None,
) -> datetime.datetime:
	"""Return current local wall-clock time in the exchange timezone.

	Args:
		cfg: Exchange schedule configuration.
		now_utc: Optional UTC datetime override for testing.

	Returns:
		Timezone-aware datetime in the configured exchange timezone.
	"""
	base = now_utc or datetime.datetime.now(datetime.timezone.utc)
	tz = resolve_timezone(cfg.timezone, cfg.utc_offset_hours)
	return base.astimezone(tz)


def is_market_active(
	cfg: ScheduleConfig,
	now_utc: datetime.datetime | None = None,
) -> bool:
	"""Check whether polling should be active at the given timestamp.

	Includes configured ``pre_open_minutes`` before open and
	``post_close_minutes`` after close.

	Args:
		cfg: Exchange schedule configuration.
		now_utc: Optional UTC datetime override for testing.

	Returns:
		True when the watcher should actively poll market quotes.
	"""
	if cfg.always_open:
		return True
	local = exchange_now(cfg, now_utc)
	if local.weekday() not in cfg.trading_days:
		return False
	if local.strftime("%Y-%m-%d") in cfg.holidays:
		return False
	start_min = parse_hhmm_minutes(cfg.open_time) - cfg.pre_open_minutes
	end_min = parse_hhmm_minutes(cfg.close_time) + cfg.post_close_minutes
	now_min = local.hour * 60 + local.minute
	return start_min <= now_min < end_min


def seconds_until_open(
	cfg: ScheduleConfig,
	now_utc: datetime.datetime | None = None,
) -> float:
	"""Calculate seconds until the next active polling window begins.

	Args:
		cfg: Exchange schedule configuration.
		now_utc: Optional UTC datetime override for testing.

	Returns:
		Seconds until next pre-open window (0.0 if already active).
	"""
	if is_market_active(cfg, now_utc):
		return 0.0
	local = exchange_now(cfg, now_utc)
	open_min = parse_hhmm_minutes(cfg.open_time) - cfg.pre_open_minutes
	start_min = max(0, open_min)
	start_h, start_m = divmod(start_min, 60)
	for day_offset in range(0, 15):
		day = local.date() + datetime.timedelta(days=day_offset)
		if day.weekday() not in cfg.trading_days:
			continue
		if day.isoformat() in cfg.holidays:
			continue
		target = datetime.datetime(
			day.year,
			day.month,
			day.day,
			start_h,
			start_m,
			tzinfo=local.tzinfo,
		)
		delta = (target - local).total_seconds()
		if delta > 0:
			return delta
	return max(60.0, cfg.off_hours_check_sec)
