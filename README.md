# hermes-topic-monitor

`hermes-topic-monitor` is a Hermes Agent skill repository for proactive web monitoring. It runs scheduled searches against `web-search-plus`, scores findings with offline heuristics, suppresses duplicates with stable title+URL hashes, and emits clean plain-text alerts that Hermes cron can deliver to Telegram, Discord, or any configured gateway.

## Features

- Topic CRUD CLI for adding, editing, listing, testing, and removing monitored topics
- Offline importance scoring with keyword matches, recency bonuses, and source quality weighting
- Hash-based deduplication stored in `~/.hermes/topic-monitor/data/seen_findings.json`
- Weekly digest generation for MEDIUM and LOW findings
- Plain-text output designed for direct delivery by `hermes cron`
- Config and state stored outside the repo in `~/.hermes/topic-monitor/`

## Repository Layout

```text
.
├── SKILL.md
├── config.example.json
├── scripts
│   ├── common.py
│   ├── digest.py
│   ├── manage_topics.py
│   └── monitor.py
└── .env.template
```

## Requirements

- Python 3.8+
- `requests` available in the environment
- Hermes Agent with native cron support
- `web-search-plus` available at `~/.hermes/plugins/web-search-plus/search.py` or via `WEB_SEARCH_PLUS_PATH`
- At least one supported search provider key exported for `web-search-plus`

## Quick Start

1. Export the environment variables you need from `.env.template`.
2. Add a topic:

```bash
python scripts/manage_topics.py add \
  --name "AI Safety" \
  --query '"AI safety" OR alignment OR evals' \
  --keywords 'policy,evaluation,benchmark,incident' \
  --frequency daily \
  --importance-threshold MEDIUM \
  --channels telegram
```

3. Preview search and scoring:

```bash
python scripts/manage_topics.py test ai-safety --limit 5 --verbose
```

4. Run the monitor:

```bash
python scripts/monitor.py --dry-run --verbose
```

5. Schedule it with Hermes:

```bash
hermes cron add topic-monitor-alerts "0 * * * *" "cd /path/to/hermes-topic-monitor && python scripts/monitor.py"
```

## Configuration

Topic configuration lives in `~/.hermes/topic-monitor/config.json` and follows this shape:

```json
{
  "topics": [
    {
      "id": "ai-safety",
      "name": "AI Safety",
      "query": "\"AI safety\" OR alignment OR evals",
      "keywords": ["policy", "evaluation", "benchmark", "incident"],
      "frequency": "daily",
      "importance_threshold": "MEDIUM",
      "channels": ["telegram"]
    }
  ]
}
```

State files:

- `~/.hermes/topic-monitor/data/seen_findings.json`
- `~/.hermes/topic-monitor/data/alert_history.jsonl`

## CLI

```bash
python scripts/manage_topics.py list
python scripts/manage_topics.py add --name "Topic" --query "query"
python scripts/manage_topics.py edit topic-id --keywords 'foo,bar'
python scripts/manage_topics.py remove topic-id
python scripts/manage_topics.py test topic-id --limit 5
python scripts/monitor.py --dry-run --verbose --topic topic-id
python scripts/digest.py --days 7
```

## Environment Variables

- `TOPIC_MONITOR_TELEGRAM_ID`: Optional routing metadata for your Hermes delivery setup
- `TOPIC_MONITOR_DATA_DIR`: Override for the base storage directory. Default: `~/.hermes/topic-monitor`
- `WEB_SEARCH_PLUS_PATH`: Path to `web-search-plus/search.py`. Default: `~/.hermes/plugins/web-search-plus/search.py`
- `SERPER_API_KEY`: Passed through to `web-search-plus`
- `TAVILY_API_KEY`: Passed through to `web-search-plus`
- `EXA_API_KEY`: Passed through to `web-search-plus`

## License

MIT
