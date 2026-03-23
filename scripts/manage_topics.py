#!/usr/bin/env python3
"""Manage topic-monitor topics."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, List, Optional

from common import ensure_topic, get_config_path, load_config, save_config, score_finding, search_web, slugify


def find_topic(config: Dict[str, Any], topic_id: str) -> Optional[Dict[str, Any]]:
    for topic in config.get("topics", []):
        if topic.get("id") == topic_id:
            return topic
    return None


def parse_keywords(value: str) -> List[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def cmd_list(_: argparse.Namespace) -> int:
    config = load_config()
    topics = [ensure_topic(topic) for topic in config.get("topics", [])]
    if not topics:
        print(f"No topics configured. Config path: {get_config_path()}")
        return 0

    print(f"Configured topics ({len(topics)}):")
    for topic in topics:
        print(f"- {topic['id']}: {topic['name']}")
        print(f"  Query: {topic['query']}")
        print(f"  Keywords: {', '.join(topic['keywords']) or '(none)'}")
        print(f"  Frequency: {topic['frequency']}")
        print(f"  Threshold: {topic['importance_threshold']}")
        print(f"  Channels: {', '.join(topic['channels']) or '(none)'}")
        print(f"  Context: {topic['context'] or '(none)'}")
        print(f"  Alert On: {', '.join(topic['alert_on']) or '(none)'}")
        print(f"  Ignore Sources: {', '.join(topic['ignore_sources']) or '(none)'}")
        print(f"  Boost Sources: {', '.join(topic['boost_sources']) or '(none)'}")
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    config = load_config()
    topic = ensure_topic(
        {
            "id": args.id or slugify(args.name),
            "name": args.name,
            "query": args.query,
            "keywords": parse_keywords(args.keywords or ""),
            "frequency": args.frequency,
            "importance_threshold": args.importance_threshold,
            "channels": parse_keywords(args.channels or ""),
            "context": args.context or "",
            "alert_on": parse_keywords(args.alert_on or ""),
            "ignore_sources": parse_keywords(args.ignore_sources or ""),
            "boost_sources": parse_keywords(args.boost_sources or ""),
        }
    )
    if not topic["query"]:
        print("error: --query is required", file=sys.stderr)
        return 1
    if find_topic(config, topic["id"]):
        print(f"error: topic '{topic['id']}' already exists", file=sys.stderr)
        return 1
    config.setdefault("topics", []).append(topic)
    save_config(config)
    print(f"Added topic '{topic['id']}' to {get_config_path()}")
    return 0


def cmd_edit(args: argparse.Namespace) -> int:
    config = load_config()
    topic = find_topic(config, args.id)
    if not topic:
        print(f"error: topic '{args.id}' not found", file=sys.stderr)
        return 1

    if args.name is not None:
        topic["name"] = args.name
    if args.query is not None:
        topic["query"] = args.query
    if args.keywords is not None:
        topic["keywords"] = parse_keywords(args.keywords)
    if args.frequency is not None:
        topic["frequency"] = args.frequency
    if args.importance_threshold is not None:
        topic["importance_threshold"] = args.importance_threshold.upper()
    if args.channels is not None:
        topic["channels"] = parse_keywords(args.channels)
    if args.context is not None:
        topic["context"] = args.context
    if args.alert_on is not None:
        topic["alert_on"] = parse_keywords(args.alert_on)
    if args.ignore_sources is not None:
        topic["ignore_sources"] = parse_keywords(args.ignore_sources)
    if args.boost_sources is not None:
        topic["boost_sources"] = parse_keywords(args.boost_sources)

    normalized = ensure_topic(topic)
    topic.clear()
    topic.update(normalized)
    save_config(config)
    print(f"Updated topic '{args.id}'")
    return 0


def cmd_remove(args: argparse.Namespace) -> int:
    config = load_config()
    topics = config.get("topics", [])
    filtered = [topic for topic in topics if topic.get("id") != args.id]
    if len(filtered) == len(topics):
        print(f"error: topic '{args.id}' not found", file=sys.stderr)
        return 1
    config["topics"] = filtered
    save_config(config)
    print(f"Removed topic '{args.id}'")
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    config = load_config()
    topic = find_topic(config, args.id)
    if not topic:
        print(f"error: topic '{args.id}' not found", file=sys.stderr)
        return 1

    topic = ensure_topic(topic)
    results, error = search_web(topic["query"], limit=args.limit, verbose=args.verbose)
    if error:
        print(f"search error: {error}", file=sys.stderr)
        return 1

    if not results:
        print(f"No results returned for topic '{topic['id']}'.")
        return 0

    print(f"Preview for topic '{topic['name']}' ({topic['id']}):")
    for idx, result in enumerate(results, start=1):
        scored = score_finding(topic, result)
        print(f"{idx}. [{scored['importance']}] {result['title']}")
        print(f"   URL: {result['url']}")
        print(f"   Published: {result.get('published_at') or 'unknown'}")
        print(f"   Source: {result.get('source') or 'Unknown'}")
        if scored.get("alert_matches"):
            print(f"   Alert conditions: {', '.join(scored['alert_matches'])}")
        print(f"   Why it matters: {scored['rationale']}")
    return 0


def cmd_export(_: argparse.Namespace) -> int:
    print(json.dumps(load_config(), indent=2, sort_keys=True))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage topic monitor topics.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    list_parser = subparsers.add_parser("list", help="List topics")
    list_parser.set_defaults(func=cmd_list)

    add_parser = subparsers.add_parser("add", help="Add a topic")
    add_parser.add_argument("--id", help="Topic identifier")
    add_parser.add_argument("--name", required=True, help="Topic name")
    add_parser.add_argument("--query", required=True, help="Search query")
    add_parser.add_argument("--keywords", help="Comma-separated keywords")
    add_parser.add_argument("--frequency", default="daily", help="Topic frequency")
    add_parser.add_argument("--importance-threshold", default="MEDIUM", help="LOW, MEDIUM, or HIGH")
    add_parser.add_argument("--channels", default="telegram", help="Comma-separated channel labels")
    add_parser.add_argument("--context", help="Optional topic context used as a monitoring hint")
    add_parser.add_argument("--alert-on", help="Comma-separated alert condition names")
    add_parser.add_argument("--ignore-sources", help="Comma-separated domains to skip entirely")
    add_parser.add_argument("--boost-sources", help="Comma-separated domains to boost for source quality")
    add_parser.set_defaults(func=cmd_add)

    edit_parser = subparsers.add_parser("edit", help="Edit a topic")
    edit_parser.add_argument("id", help="Topic identifier")
    edit_parser.add_argument("--name")
    edit_parser.add_argument("--query")
    edit_parser.add_argument("--keywords", help="Comma-separated keywords")
    edit_parser.add_argument("--frequency")
    edit_parser.add_argument("--importance-threshold", help="LOW, MEDIUM, or HIGH")
    edit_parser.add_argument("--channels", help="Comma-separated channel labels")
    edit_parser.add_argument("--context")
    edit_parser.add_argument("--alert-on", help="Comma-separated alert condition names")
    edit_parser.add_argument("--ignore-sources", help="Comma-separated domains to skip entirely")
    edit_parser.add_argument("--boost-sources", help="Comma-separated domains to boost for source quality")
    edit_parser.set_defaults(func=cmd_edit)

    remove_parser = subparsers.add_parser("remove", help="Remove a topic")
    remove_parser.add_argument("id", help="Topic identifier")
    remove_parser.set_defaults(func=cmd_remove)

    test_parser = subparsers.add_parser("test", help="Run a search preview for one topic")
    test_parser.add_argument("id", help="Topic identifier")
    test_parser.add_argument("--limit", type=int, default=5, help="Maximum results to preview")
    test_parser.add_argument("--verbose", action="store_true", help="Show search parsing failures")
    test_parser.set_defaults(func=cmd_test)

    export_parser = subparsers.add_parser("export", help="Print the current config as JSON")
    export_parser.set_defaults(func=cmd_export)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
