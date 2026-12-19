"""Profile JSON loader, serializer, and CLI input-gradient parser."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any

from indexify.models.config import (
	FeeTaxConfig,
	GradientRung,
	NotifyConfig,
	RiskConfig,
	ScheduleConfig,
	TrailingConfig,
	WatchProfile,
)


def parse_gradient_spec(spec: str) -> tuple[GradientRung, ...]:
	"""Parse a compact CLI gradient string into GradientRung objects.

	Supports absolute prices (``"320:20,360:30,395:30,405:20"``) or
	percentage gains (``"+20%:25,+45%:35,+55%:40"``). The optional value
	after ``:`` sets ``sell_pct`` (default 0 for index alerts).

	Args:
		spec: Comma-separated ``level[:sell_pct]`` string.

	Returns:
		Tuple of parsed GradientRung objects.

	Raises:
		ValueError: If any entry cannot be parsed into a valid number.
	"""
	rungs: list[GradientRung] = []
	for idx, raw_item in enumerate(spec.split(","), start=1):
		item = raw_item.strip()
		if not item:
			continue
		parts = item.split(":", 1)
		level_txt = parts[0].strip()
		sell_pct = float(parts[1].strip()) if len(parts) > 1 else None
		if level_txt.endswith("%"):
			pct = float(level_txt[:-1].lstrip("+"))
			rungs.append(
				GradientRung(
					rung_id=f"cli_r{idx}",
					label=f"Rung {idx} (+{pct:g}%)",
					target_pct=pct,
					sell_pct=sell_pct,
				)
			)
		else:
			price = float(level_txt)
			rungs.append(
				GradientRung(
					rung_id=f"cli_r{idx}",
					label=f"Rung {idx} ({price:g})",
					target_price=price,
					sell_pct=sell_pct,
				)
			)
	return tuple(rungs)


def _load_gradient_rungs(
	raw_list: list[dict[str, Any]],
) -> tuple[GradientRung, ...]:
	"""Build GradientRung instances from raw JSON profile dictionaries.

	Args:
		raw_list: List of rung configuration dictionaries.

	Returns:
		Tuple of validated GradientRung objects.
	"""
	rungs: list[GradientRung] = []
	for idx, row in enumerate(raw_list, start=1):
		rungs.append(
			GradientRung(
				rung_id=str(row.get("rung_id") or f"r{idx}"),
				label=str(
					row.get("label") or f"Tranche {idx}"
				),
				target_price=row.get("target_price"),
				target_pct=row.get("target_pct"),
				sell_shares=row.get("sell_shares"),
				sell_pct=row.get("sell_pct"),
				note=str(row.get("note") or ""),
			)
		)
	return tuple(rungs)


def _filter_dataclass_kwargs(
	cls: type[Any],
	data: dict[str, Any],
) -> dict[str, Any]:
	"""Filter a dictionary to valid dataclass field names and tuples.

	Args:
		cls: Target dataclass type.
		data: Raw dictionary from JSON.

	Returns:
		Filtered keyword arguments dictionary.
	"""
	fields = {f.name for f in dataclasses.fields(cls)}
	out: dict[str, Any] = {}
	for key, val in data.items():
		if key not in fields:
			continue
		if isinstance(val, list):
			out[key] = tuple(val)
		else:
			out[key] = val
	return out


def load_profile(profile_path: str | Path) -> WatchProfile:
	"""Load and validate a WatchProfile from a JSON file on disk.

	Args:
		profile_path: Path to a JSON watch profile file.

	Returns:
		Hydrated WatchProfile instance.

	Raises:
		ValueError: If required fields like ``symbol`` are missing.
	"""
	raw = json.loads(Path(profile_path).read_text(encoding="utf-8"))
	if not isinstance(raw, dict) or not raw.get("symbol"):
		raise ValueError(
			"Profile JSON must be an object with 'symbol'."
		)
	name = str(raw.get("profile_name") or Path(profile_path).stem)
	fees_kw = _filter_dataclass_kwargs(FeeTaxConfig, raw.get("fees", {}))
	fees = FeeTaxConfig(**fees_kw)
	trailing = TrailingConfig(
		**_filter_dataclass_kwargs(
			TrailingConfig, raw.get("trailing", {})
		)
	)
	risk = RiskConfig(
		**_filter_dataclass_kwargs(RiskConfig, raw.get("risk", {}))
	)
	schedule = ScheduleConfig(
		**_filter_dataclass_kwargs(
			ScheduleConfig, raw.get("schedule", {})
		)
	)
	notify = NotifyConfig(
		**_filter_dataclass_kwargs(NotifyConfig, raw.get("notify", {}))
	)
	rungs = _load_gradient_rungs(raw.get("gradient") or [])
	fallbacks = tuple(raw.get("fallback_providers") or ())
	disp = str(raw.get("display_name") or raw["symbol"]).strip()
	return WatchProfile(
		profile_name=name,
		symbol=str(raw["symbol"]).strip(),
		display_name=disp,
		provider=str(raw.get("provider") or "auto").strip(),
		fallback_providers=fallbacks,
		currency=str(raw.get("currency") or "MAD").strip(),
		entry_price=float(raw.get("entry_price") or 0.0),
		reference_price=raw.get("reference_price"),
		total_shares=int(raw.get("total_shares") or 0),
		state_path=str(raw.get("state_path") or f"state/{name}.json"),
		gradient=rungs,
		fees=fees,
		trailing=trailing,
		risk=risk,
		schedule=schedule,
		notify=notify,
	)


def apply_cli_overrides(
	profile: WatchProfile,
	overrides: dict[str, Any],
) -> WatchProfile:
	"""Return a new WatchProfile with non-None CLI flag overrides applied.

	Args:
		profile: Base WatchProfile loaded from JSON or defaults.
		overrides: Dictionary of CLI override keys and values.

	Returns:
		Updated WatchProfile copy.
	"""
	sched = profile.schedule
	notify = profile.notify
	if overrides.get("poll_interval") is not None:
		poll_sec = float(overrides["poll_interval"])
		sched = dataclasses.replace(sched, poll_interval_sec=poll_sec)
	if overrides.get("always_open"):
		sched = dataclasses.replace(sched, always_open=True)
	if overrides.get("channels"):
		raw_ch = str(overrides["channels"]).split(",")
		ch = tuple(c.strip() for c in raw_ch if c.strip())
		notify = dataclasses.replace(notify, channels=ch)
	if overrides.get("ntfy_topic"):
		notify = dataclasses.replace(
			notify, ntfy_topic=str(overrides["ntfy_topic"])
		)
	if overrides.get("telegram_token"):
		notify = dataclasses.replace(
			notify, telegram_token=str(overrides["telegram_token"])
		)
	if overrides.get("telegram_chat_id"):
		chat_id = str(overrides["telegram_chat_id"])
		notify = dataclasses.replace(notify, telegram_chat_id=chat_id)
	gradient = profile.gradient
	if overrides.get("gradient"):
		gradient = parse_gradient_spec(str(overrides["gradient"]))
	return dataclasses.replace(
		profile,
		symbol=overrides.get("symbol") or profile.symbol,
		provider=overrides.get("provider") or profile.provider,
		entry_price=(
			float(overrides["entry_price"])
			if overrides.get("entry_price") is not None
			else profile.entry_price
		),
		total_shares=(
			int(overrides["shares"])
			if overrides.get("shares") is not None
			else profile.total_shares
		),
		state_path=overrides.get("state_path") or profile.state_path,
		gradient=gradient,
		schedule=sched,
		notify=notify,
	)
