#!/usr/bin/env python3
"""Create a topic quickly with sane defaults."""

from __future__ import annotations

import argparse
import sys

from common import load_config, save_config, ensure_topic, slugify


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Create a topic with smart defaults.")
    parser.add_argument("name", help="Topic name")
    parser.add_argument("--frequency", choices=["hourly", "daily", "weekly"], default="daily")
    parser.add_argument("--importance", choices=["HIGH", "MEDIUM", "LOW"], default="MEDIUM")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    config = load_config()
    topic_id = slugify(args.name)
    if any(topic.get("id") == topic_id for topic in config.get("topics", [])):
        print("error: topic '{0}' already exists".format(topic_id), file=sys.stderr)
        return 1

    topic = ensure_topic(
        {
            "id": topic_id,
            "name": args.name,
            "query": args.name,
            "keywords": [args.name],
            "frequency": args.frequency,
            "importance_threshold": args.importance,
            "channels": ["telegram"],
        }
    )
    config.setdefault("topics", []).append(topic)
    save_config(config)
    print("Created topic '{0}' with id '{1}'".format(args.name, topic_id))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
