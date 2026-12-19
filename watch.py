#!/usr/bin/env python3
"""Root command-line launcher for the Indexify global exit watcher."""

from __future__ import annotations

import sys

from indexify.runtime.cli import main


def run() -> int:
	"""Invoke the Indexify CLI and return its exit code.

	Returns:
		Process exit status integer.
	"""
	return main()


if __name__ == "__main__":
	sys.exit(run())
