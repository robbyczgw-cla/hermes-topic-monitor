#!/usr/bin/env python3
"""Interactive onboarding for hermes-topic-monitor."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, Optional

from common import DEFAULT_SETTINGS, ensure_topic, get_base_dir, load_config, save_config, slugify

PROVIDER_KEYS = ("SERPER_API_KEY", "TAVILY_API_KEY", "EXA_API_KEY")


def prompt(message: str, default: Optional[str] = None) -> str:
    suffix = " [{0}]".format(default) if default else ""
    value = input("{0}{1}: ".format(message, suffix)).strip()
    return value or (default or "")


def prompt_topic() -> Optional[Dict[str, str]]:
    name = prompt("First topic name")
    if not name:
        return None
    query = prompt("Search query", name)
    keywords = prompt("Comma-separated keywords", name)
    frequency = prompt("Frequency (hourly/daily/weekly)", "daily").lower()
    importance = prompt("Importance threshold (HIGH/MEDIUM/LOW)", "MEDIUM").upper()
    return {
        "id": slugify(name),
        "name": name,
        "query": query,
        "keywords": [part.strip() for part in keywords.split(",") if part.strip()],
        "frequency": frequency,
        "importance_threshold": importance,
        "channels": ["telegram"],
    }


def write_env(base_dir: Path, values: Dict[str, str]) -> Path:
    env_path = base_dir / ".env"
    base_dir.mkdir(parents=True, exist_ok=True)
    lines = []
    for key in PROVIDER_KEYS:
        lines.append("{0}={1}".format(key, values.get(key, "")))
    lines.append("TOPIC_MONITOR_TELEGRAM_ID={0}".format(values.get("TOPIC_MONITOR_TELEGRAM_ID", "")))
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return env_path


def print_cron_examples(settings: Dict[str, str]) -> None:
    digest_time = settings.get("digest_time", DEFAULT_SETTINGS["digest_time"])
    hours, minutes = digest_time.split(":", 1)
    day_map = {
        "monday": 1,
        "tuesday": 2,
        "wednesday": 3,
        "thursday": 4,
        "friday": 5,
        "saturday": 6,
        "sunday": 0,
    }
    digest_day = day_map.get(settings.get("digest_day", DEFAULT_SETTINGS["digest_day"]).lower(), 1)
    print("")
    print("Suggested Hermes cron commands:")
    print('hermes cron add topic-monitor-hourly "0 * * * *" "cd /tmp/hermes-topic-monitor && python3 scripts/monitor.py --frequency hourly"')
    print('hermes cron add topic-monitor-daily "0 9 * * *" "cd /tmp/hermes-topic-monitor && python3 scripts/monitor.py --frequency daily"')
    print(
        'hermes cron add topic-monitor-digest "{0} {1} * * {2}" "cd /tmp/hermes-topic-monitor && python3 scripts/digest.py --days 7"'.format(
            int(minutes), int(hours), digest_day
        )
    )


def build_parser() -> argparse.ArgumentParser:
    return argparse.ArgumentParser(description="Interactive setup for hermes-topic-monitor.")


def main() -> int:
    build_parser().parse_args()
    values: Dict[str, str] = {}

    while not any(values.get(key) for key in PROVIDER_KEYS):
        print("Enter at least one search provider API key. Leave unused providers blank.")
        for key in PROVIDER_KEYS:
            values[key] = prompt(key)
        if not any(values.get(key) for key in PROVIDER_KEYS):
            print("At least one provider key is required.")

    values["TOPIC_MONITOR_TELEGRAM_ID"] = prompt("Optional Telegram ID")
    base_dir = get_base_dir()
    env_path = write_env(base_dir, values)
    print("Wrote environment file to {0}".format(env_path))

    config = load_config()
    topic = prompt_topic()
    if topic:
        topics = config.setdefault("topics", [])
        if any(item.get("id") == topic["id"] for item in topics):
            print("Skipped first topic because '{0}' already exists.".format(topic["id"]))
        else:
            topics.append(ensure_topic(topic))
            save_config(config)
            print("Added first topic '{0}'.".format(topic["id"]))

    print_cron_examples(config.get("settings", DEFAULT_SETTINGS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
