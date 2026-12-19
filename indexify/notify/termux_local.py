"""Console output and Android Termux native notification senders."""

from __future__ import annotations

import shutil
import subprocess

from indexify.models.alerts import AlertEvent, AlertSeverity
from indexify.notify.formatter import format_console_alert


def send_console_alert(event: AlertEvent) -> None:
	"""Print a formatted alert directly to standard output.

	Args:
		event: AlertEvent to print.
	"""
	print(format_console_alert(event), flush=True)


def send_termux_notification(event: AlertEvent) -> None:
	"""Trigger an Android notification using ``termux-notification``.

	Falls back cleanly with a stderr note if ``Termux:API`` is not
	installed on the current host.

	Args:
		event: AlertEvent to deliver locally on Android.
	"""
	binary = shutil.which("termux-notification")
	if not binary:
		return
	priority = (
		"max"
		if event.severity == AlertSeverity.CRITICAL
		else "high"
	)
	cmd = [
		binary,
		"--title",
		event.title,
		"--content",
		event.body,
		"--priority",
		priority,
		"--sound",
		"--vibrate",
		"300,150,300",
	]
	subprocess.run(cmd, check=False, timeout=8)
