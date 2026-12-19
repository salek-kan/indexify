"""Command-line interface for Indexify global index and IPO watcher."""

from __future__ import annotations

import argparse
from typing import Sequence

from indexify.models.config import WatchProfile
from indexify.providers.replay import ReplayProvider, load_replay_tape
from indexify.providers.router import FallbackProvider
from indexify.runtime.loader import apply_cli_overrides, load_profile
from indexify.runtime.simulator import run_simulation
from indexify.runtime.watcher import format_heartbeat, run_watch_loop
from indexify.runtime.wizard import build_profile_interactive, save_profile
from indexify.state.store import load_state


def build_parser() -> argparse.ArgumentParser:
	"""Construct the top-level CLI argument parser with subcommands.

	Returns:
		Configured ``argparse.ArgumentParser`` instance.
	"""
	parser = argparse.ArgumentParser(
		prog="watch.py",
		description="Indexify — global index & IPO exit watcher.",
	)
	sub = parser.add_subparsers(dest="command", required=True)
	for cmd in ("check", "run", "simulate"):
		p = sub.add_parser(cmd, help=f"{cmd.capitalize()} a profile.")
		p.add_argument("--profile", help="Path to profile JSON.")
		p.add_argument("--symbol", help="Override symbol or ISIN.")
		p.add_argument("--provider", help="auto, medias24, yahoo.")
		p.add_argument("--entry-price", type=float, help="Entry.")
		p.add_argument("--shares", type=int, help="Share count.")
		p.add_argument("--gradient", help="320:20,395:35,405:20")
		p.add_argument("--channels", help="console,ntfy,telegram")
		p.add_argument("--ntfy-topic", help="ntfy.sh topic.")
		p.add_argument("--telegram-token", help="Bot token.")
		p.add_argument("--telegram-chat-id", help="Chat ID.")
		p.add_argument("--poll-interval", type=float, help="Sec.")
		p.add_argument("--state-path", help="State JSON path.")
		p.add_argument(
			"--always-open",
			action="store_true",
			help="Ignore market hours schedule.",
		)
		if cmd == "run":
			p.add_argument(
				"--continuous",
				action="store_true",
				help="Run 24/7 with off-hours sleep.",
			)
			p.add_argument(
				"--max-polls",
				type=int,
				default=0,
				help="Stop after N polls (0 = unlimited).",
			)
		if cmd == "simulate":
			p.add_argument(
				"--tape",
				required=True,
				help="JSON replay tick tape file.",
			)
	init_p = sub.add_parser("init", help="Create a custom profile JSON.")
	init_p.add_argument(
		"--out",
		default="profiles/custom_profile.json",
		help="Output path for generated profile JSON.",
	)
	return parser


def _resolve_profile(args: argparse.Namespace) -> WatchProfile:
	"""Load a profile from disk or synthesize one from CLI arguments.

	Args:
		args: Parsed CLI namespace.

	Returns:
		WatchProfile with CLI overrides applied.

	Raises:
		ValueError: If neither ``--profile`` nor ``--symbol`` is given.
	"""
	if args.profile:
		base = load_profile(args.profile)
	elif args.symbol:
		name = args.symbol.lower().replace("^", "")
		base = WatchProfile(
			profile_name=name,
			symbol=args.symbol,
			display_name=args.symbol,
		)
	else:
		raise ValueError("Provide --profile <file> or --symbol <SYM>.")
	return apply_cli_overrides(base, vars(args))


def _cmd_check(profile: WatchProfile) -> int:
	"""Fetch and print one live quote without mutating alert state.

	Args:
		profile: Resolved WatchProfile.

	Returns:
		Process exit code (0 on success).
	"""
	provider = FallbackProvider(
		symbol=profile.symbol,
		primary=profile.provider,
		fallbacks=profile.fallback_providers,
	)
	state = load_state(
		profile.state_path, profile.profile_name, profile.symbol
	)
	quote = provider.fetch_quote(profile.symbol)
	print(format_heartbeat(profile, quote, state), flush=True)
	return 0


def _cmd_simulate(profile: WatchProfile, tape_path: str) -> int:
	"""Replay a simulated JSON tick tape through Layers 3-6.

	Args:
		profile: Resolved WatchProfile.
		tape_path: Path to a JSON tick tape file.

	Returns:
		Process exit code (0 on success).
	"""
	ticks = load_replay_tape(tape_path)
	replay = ReplayProvider(ticks=ticks, currency=profile.currency)
	fired = run_simulation(profile, replay, dispatch=True)
	print(f"\nSimulation complete: {len(fired)} alert(s) triggered.")
	return 0


def main(argv: Sequence[str] | None = None) -> int:
	"""Main CLI entry point for Indexify.

	Args:
		argv: Optional argument list (defaults to ``sys.argv[1:]``).

	Returns:
		Integer exit code.
	"""
	args = build_parser().parse_args(argv)
	if args.command == "init":
		profile = build_profile_interactive()
		dest = save_profile(profile, args.out)
		print(f"Saved custom profile to {dest}")
		return 0
	profile = _resolve_profile(args)
	if args.command == "check":
		return _cmd_check(profile)
	if args.command == "simulate":
		return _cmd_simulate(profile, args.tape)
	provider = FallbackProvider(
		symbol=profile.symbol,
		primary=profile.provider,
		fallbacks=profile.fallback_providers,
	)
	run_watch_loop(
		profile,
		provider,
		continuous=bool(args.continuous),
		max_polls=int(args.max_polls),
	)
	return 0
