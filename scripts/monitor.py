#!/usr/bin/env python3
"""Run topic monitoring and emit Hermes-friendly alert text."""

from __future__ import annotations

import argparse
import sys
from typing import Any, Dict, List, Optional, Tuple

from common import (
    IMPORTANCE_ORDER,
    ensure_topic,
    finding_hash,
    format_monitor_output,
    isoformat,
    load_config,
    load_seen_findings,
    meets_threshold,
    now_utc,
    prune_seen_findings,
    save_seen_findings,
    score_finding,
    search_web,
    append_jsonl,
    get_alert_history_path,
)


def topic_matches(topic: Dict[str, Any], topic_filter: Optional[str]) -> bool:
    if not topic_filter:
        return True
    return topic["id"] == topic_filter or topic["name"].lower() == topic_filter.lower()


def monitor_topic(
    topic: Dict[str, Any],
    seen: Dict[str, Dict[str, Any]],
    dry_run: bool = False,
    verbose: bool = False,
) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    results, error = search_web(topic["query"], limit=10, verbose=verbose)
    if error:
        return [], error

    findings: List[Dict[str, Any]] = []
    for result in results:
        if not result.get("url") or not result.get("title"):
            continue
        fingerprint = finding_hash(result["title"], result["url"])
        if fingerprint in seen:
            continue

        scored = score_finding(topic, result)
        if not meets_threshold(scored["importance"], topic["importance_threshold"]):
            continue

        finding = {
            "finding_id": fingerprint,
            "topic_id": topic["id"],
            "topic_name": topic["name"],
            "title": result["title"],
            "url": result["url"],
            "snippet": result["snippet"],
            "source": result["source"],
            "published_at": result["published_at"],
            "importance": scored["importance"],
            "score": scored["score"],
            "rationale": scored["rationale"],
            "keyword_hits": scored["keyword_hits"],
            "delivered_at": isoformat(now_utc()),
        }
        findings.append(finding)

        if not dry_run:
            seen[fingerprint] = {
                "topic_id": topic["id"],
                "title": finding["title"],
                "url": finding["url"],
                "first_seen": finding["delivered_at"],
                "importance": finding["importance"],
            }

    findings.sort(key=lambda item: (IMPORTANCE_ORDER.get(item["importance"], 0), item["score"]), reverse=True)
    return findings, None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Monitor configured topics and emit alert text.")
    parser.add_argument("--dry-run", action="store_true", help="Do not update seen-findings state")
    parser.add_argument("--verbose", action="store_true", help="Print search errors to stderr")
    parser.add_argument("--topic", help="Monitor only one topic id or exact topic name")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    config = load_config()
    topics = [ensure_topic(topic) for topic in config.get("topics", [])]
    topics = [topic for topic in topics if topic_matches(topic, args.topic)]

    if not topics:
        print("Topic Monitor: no matching topics configured.")
        return 0

    seen = prune_seen_findings(load_seen_findings())
    findings_by_topic: List[Tuple[Dict[str, Any], List[Dict[str, Any]]]] = []
    errors: List[str] = []

    for topic in topics:
        findings, error = monitor_topic(topic, seen, dry_run=args.dry_run, verbose=args.verbose)
        if error:
            errors.append(f"{topic['id']}: {error}")
            continue
        if findings:
            findings_by_topic.append((topic, findings))
            if not args.dry_run:
                for finding in findings:
                    append_jsonl(get_alert_history_path(), finding)

    if not args.dry_run:
        save_seen_findings(seen)

    if errors and args.verbose:
        for error in errors:
            print(f"warning: {error}", file=sys.stderr)

    print(format_monitor_output(findings_by_topic))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
