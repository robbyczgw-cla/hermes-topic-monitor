---
name: topic-monitor
description: Proactive topic monitoring with AI importance scoring. Monitors web for topics on a schedule, scores findings HIGH/MEDIUM/LOW, delivers alerts via Hermes cron. Integrates with web-search-plus.
tags:
  - monitoring
  - research
  - cron
  - web-search
  - alerts
  - proactive
---

# Topic Monitor

Topic Monitor is a Hermes skill repository for proactive web monitoring. It stores topic configuration in `~/.hermes/topic-monitor/config.json`, tracks seen findings in `~/.hermes/topic-monitor/data/seen_findings.json`, and records delivered alerts in `~/.hermes/topic-monitor/data/alert_history.jsonl`.

## Requirements

- Python 3.8+
- Hermes Agent with `hermes cron`
- `web-search-plus` installed at `~/.hermes/plugins/web-search-plus/search.py` or available through `WEB_SEARCH_PLUS_PATH`
- A configured search provider key for `web-search-plus`

## Environment Variables

- `TOPIC_MONITOR_TELEGRAM_ID`: Optional destination metadata for your Hermes gateway setup
- `TOPIC_MONITOR_DATA_DIR`: Optional override for the base storage directory. Default: `~/.hermes/topic-monitor`
- `WEB_SEARCH_PLUS_PATH`: Path to `web-search-plus` search script. Default: `~/.hermes/plugins/web-search-plus/search.py`
- `SERPER_API_KEY`: Optional provider key passed through to `web-search-plus`
- `TAVILY_API_KEY`: Optional provider key passed through to `web-search-plus`
- `EXA_API_KEY`: Optional provider key passed through to `web-search-plus`

## Setup

1. Copy `.env.template` into your preferred secrets workflow and export the variables you need.
2. Copy `config.example.json` to `~/.hermes/topic-monitor/config.json`, or create topics with:

```bash
python scripts/manage_topics.py add \
  --name "AI Safety" \
  --query '"AI safety" OR alignment OR evals' \
  --keywords 'policy,evaluation,benchmark,incident' \
  --frequency daily \
  --importance-threshold MEDIUM \
  --channels telegram
```

3. Validate one topic:

```bash
python scripts/manage_topics.py test ai-safety --limit 5 --verbose
```

4. Run the monitor manually:

```bash
python scripts/monitor.py --dry-run --verbose
```

## Hermes Cron Examples

Deliver high-signal alerts every hour:

```bash
hermes cron add topic-monitor-alerts "0 * * * *" "cd /path/to/hermes-topic-monitor && python scripts/monitor.py"
```

Deliver a digest every Monday at 09:00 UTC:

```bash
hermes cron add topic-monitor-digest "0 9 * * 1" "cd /path/to/hermes-topic-monitor && python scripts/digest.py --days 7"
```

Run a single topic on a tighter schedule:

```bash
hermes cron add topic-monitor-ai "*/30 * * * *" "cd /path/to/hermes-topic-monitor && python scripts/monitor.py --topic ai-safety"
```

`monitor.py` prints alert text directly to stdout so Hermes cron can hand it off to the configured delivery gateway.

## Commands

- `python scripts/manage_topics.py list`
- `python scripts/manage_topics.py add ...`
- `python scripts/manage_topics.py edit <topic-id> ...`
- `python scripts/manage_topics.py remove <topic-id>`
- `python scripts/manage_topics.py test <topic-id> --limit 5`
- `python scripts/monitor.py --dry-run --verbose --topic <topic-id>`
- `python scripts/digest.py --days 7`

