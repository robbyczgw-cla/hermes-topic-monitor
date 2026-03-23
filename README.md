# hermes-topic-monitor

`hermes-topic-monitor` is a Hermes skill repository for proactive web monitoring. It runs scheduled searches against `web-search-plus`, scores findings with an offline weighted scorer, suppresses duplicates, rate-limits noisy topics, and emits plain-text alerts that Hermes cron can deliver directly.

## Features

- Topic CRUD with `scripts/manage_topics.py`
- Weighted `0.0-1.0` scoring across keyword match, freshness, source quality, and alert conditions
- Negative keyword blocking with `-keyword` syntax
- Per-topic `boost_sources` and `ignore_sources`
- Alert condition detection for:
  `model_release`, `price_change`, `patch_version`, `critical_cve`, `zero_day`, `funding_round`, `acquisition`, `product_launch`
- Score thresholds:
  `HIGH >= 0.8`, `MEDIUM >= 0.6`, `LOW >= 0.4`
- Hash-based deduplication with configurable `deduplication_window_hours`
- Daily rate limiting with per-topic caps
- Quiet hours support that suppresses delivery but still records findings in history
- Weekly digest generation for MEDIUM and LOW findings
- One-line topic creation with `scripts/quick.py`
- Interactive onboarding with `scripts/setup.py`

## Requirements

- Python 3.8+
- `requests`
- Hermes Agent with `hermes cron`
- `web-search-plus` at `~/.hermes/plugins/web-search-plus/search.py` or via `WEB_SEARCH_PLUS_PATH`
- At least one search provider key: `SERPER_API_KEY`, `TAVILY_API_KEY`, or `EXA_API_KEY`

## Quick Start

Interactive setup:

```bash
python3 scripts/setup.py
```

One-line topic creation:

```bash
python3 scripts/quick.py "AI Safety" --frequency daily --importance MEDIUM
```

Manual topic creation:

```bash
python3 scripts/manage_topics.py add \
  --name "AI Safety" \
  --query '"AI safety" OR alignment OR evals' \
  --keywords 'policy,evaluation,benchmark,incident,-clickbait' \
  --frequency daily \
  --importance-threshold MEDIUM \
  --channels telegram \
  --context "Track meaningful AI safety research, policy, and incident updates." \
  --alert-on 'model_release,critical_cve,product_launch' \
  --ignore-sources 'example.com' \
  --boost-sources 'openai.com,anthropic.com,deepmind.google'
```

Preview scoring:

```bash
python3 scripts/manage_topics.py test ai-safety --limit 5 --verbose
```

Run only hourly topics:

```bash
python3 scripts/monitor.py --frequency hourly --dry-run --verbose
```

Run only daily topics:

```bash
python3 scripts/monitor.py --frequency daily --dry-run --verbose
```

## Configuration

Configuration lives in `~/.hermes/topic-monitor/config.json`.

```json
{
  "settings": {
    "digest_day": "monday",
    "digest_time": "09:00",
    "max_alerts_per_day": 20,
    "max_alerts_per_topic_per_day": 5,
    "deduplication_window_hours": 168,
    "quiet_hours": null,
    "learning_enabled": false
  },
  "topics": [
    {
      "id": "ai-safety",
      "name": "AI Safety",
      "query": "\"AI safety\" OR alignment OR evals",
      "keywords": ["policy", "benchmark", "-clickbait"],
      "frequency": "daily",
      "importance_threshold": "MEDIUM",
      "channels": ["telegram"],
      "context": "Optional monitoring hint",
      "alert_on": ["model_release", "critical_cve"],
      "ignore_sources": ["example.com"],
      "boost_sources": ["openai.com"]
    }
  ]
}
```

### Topic Fields

- `keywords`: normal keywords plus optional negative keywords prefixed with `-`
- `context`: optional free-text description for monitoring hints and operator memory
- `alert_on`: list of alert condition names to promote high-signal findings
- `ignore_sources`: domains skipped entirely
- `boost_sources`: domains that receive a `+0.3` source-quality bonus

### Settings Fields

- `digest_day`: weekly digest day, default `monday`
- `digest_time`: weekly digest time in `HH:MM`, default `09:00`
- `max_alerts_per_day`: default `20`
- `max_alerts_per_topic_per_day`: default `5`
- `deduplication_window_hours`: default `168`
- `quiet_hours`: either `null` or `{"start":"22:00","end":"07:00"}`
- `learning_enabled`: reserved flag, default `false`

## Commands

```bash
python3 scripts/manage_topics.py list
python3 scripts/manage_topics.py add --name "Topic" --query "query"
python3 scripts/manage_topics.py edit topic-id --keywords 'foo,bar,-rumor'
python3 scripts/manage_topics.py remove topic-id
python3 scripts/manage_topics.py test topic-id --limit 5
python3 scripts/quick.py "Topic Name" --frequency hourly --importance HIGH
python3 scripts/setup.py
python3 scripts/monitor.py --frequency hourly
python3 scripts/monitor.py --frequency daily --topic topic-id
python3 scripts/digest.py --days 7
```

## Hermes Cron Examples

Hourly topics:

```bash
hermes cron add topic-monitor-hourly "0 * * * *" "cd /home/hermes/hermes-topic-monitor && python3 scripts/monitor.py --frequency hourly"
```

Daily topics:

```bash
hermes cron add topic-monitor-daily "0 9 * * *" "cd /home/hermes/hermes-topic-monitor && python3 scripts/monitor.py --frequency daily"
```

Weekly digest:

```bash
hermes cron add topic-monitor-digest "0 9 * * 1" "cd /home/hermes/hermes-topic-monitor && python3 scripts/digest.py --days 7"
```

## State

- `~/.hermes/topic-monitor/config.json`
- `~/.hermes/topic-monitor/.env`
- `~/.hermes/topic-monitor/data/seen_findings.json`
- `~/.hermes/topic-monitor/data/alert_history.jsonl`
- `~/.hermes/topic-monitor/data/state.json`

## Environment Variables

- `TOPIC_MONITOR_TELEGRAM_ID`
- `TOPIC_MONITOR_DATA_DIR`
- `WEB_SEARCH_PLUS_PATH`
- `SERPER_API_KEY`
- `TAVILY_API_KEY`
- `EXA_API_KEY`

## License

MIT
