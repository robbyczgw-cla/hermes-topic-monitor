#!/usr/bin/env python3
"""Compile a weekly digest from delivered MEDIUM and LOW findings."""

from __future__ import annotations

import argparse
from datetime import timedelta

from common import UTC, format_digest_output, load_history, now_utc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Create a digest of lower-priority findings.")
    parser.add_argument("--days", type=int, default=7, help="Look back this many days")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    since = now_utc() - timedelta(days=max(args.days, 1))
    entries = load_history(since=since)
    filtered = [entry for entry in entries if entry.get("importance") in {"MEDIUM", "LOW"}]
    print(format_digest_output(filtered, since.astimezone(UTC)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

