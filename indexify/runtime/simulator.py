"""Offline tick-tape simulation runner for pre-IPO verification."""

from __future__ import annotations

import time

from indexify.models.alerts import AlertEvent, WatcherState
from indexify.models.config import WatchProfile
from indexify.providers.replay import ReplayProvider
from indexify.runtime.watcher import format_heartbeat, run_single_poll


def run_simulation(
	profile: WatchProfile,
	provider: ReplayProvider,
	dispatch: bool = True,
) -> list[AlertEvent]:
	"""Replay every tick in a ReplayProvider and return fired alerts.

	Args:
		profile: Active WatchProfile.
		provider: ReplayProvider loaded with simulated ticks.
		dispatch: When True, dispatch alerts to configured channels.

	Returns:
		Combined list of all AlertEvent objects fired across the tape.
	"""
	state = WatcherState(
		profile_name=profile.profile_name,
		symbol=profile.symbol,
	)
	all_events: list[AlertEvent] = []
	base_ts = time.time()
	step = 0
	while provider.has_more():
		quote, events = run_single_poll(
			profile,
			provider,
			state,
			now_ts=base_ts + step * 15.0,
			dispatch=dispatch,
		)
		if quote is not None:
			line = format_heartbeat(profile, quote, state)
			print(line, flush=True)
		all_events.extend(events)
		step += 1
	return all_events
