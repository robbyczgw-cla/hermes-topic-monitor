#!/usr/bin/env python3
"""Shared helpers for the Hermes topic monitor scripts."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

UTC = timezone.utc
IMPORTANCE_ORDER = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}
DEFAULT_WEB_SEARCH_PLUS_PATH = "~/.hermes/plugins/web-search-plus/search.py"


def expand_path(value: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(value))).resolve()


def get_base_dir() -> Path:
    base = os.environ.get("TOPIC_MONITOR_DATA_DIR")
    if base:
        return expand_path(base)
    return expand_path("~/.hermes/topic-monitor")


def get_data_dir() -> Path:
    return get_base_dir() / "data"


def get_config_path() -> Path:
    return get_base_dir() / "config.json"


def get_seen_findings_path() -> Path:
    return get_data_dir() / "seen_findings.json"


def get_alert_history_path() -> Path:
    return get_data_dir() / "alert_history.jsonl"


def now_utc() -> datetime:
    return datetime.now(tz=UTC)


def isoformat(dt: datetime) -> str:
    return dt.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_datetime(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def days_since(value: Optional[str]) -> Optional[float]:
    parsed = parse_datetime(value)
    if not parsed:
        return None
    delta = now_utc() - parsed
    return delta.total_seconds() / 86400.0


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return default


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")


def append_jsonl(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, sort_keys=True))
        handle.write("\n")


def load_config() -> Dict[str, Any]:
    config = read_json(get_config_path(), {"topics": []})
    topics = config.get("topics")
    if not isinstance(topics, list):
        config["topics"] = []
    return config


def save_config(config: Dict[str, Any]) -> None:
    if "topics" not in config or not isinstance(config["topics"], list):
        raise ValueError("config must contain a topics list")
    write_json(get_config_path(), config)


def load_seen_findings() -> Dict[str, Dict[str, Any]]:
    payload = read_json(get_seen_findings_path(), {})
    return payload if isinstance(payload, dict) else {}


def save_seen_findings(seen: Dict[str, Dict[str, Any]]) -> None:
    write_json(get_seen_findings_path(), seen)


def load_history(since: Optional[datetime] = None) -> List[Dict[str, Any]]:
    path = get_alert_history_path()
    if not path.exists():
        return []
    entries: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if since:
                delivered_at = parse_datetime(item.get("delivered_at"))
                if delivered_at and delivered_at < since:
                    continue
            entries.append(item)
    return entries


def slugify(value: str) -> str:
    chars = []
    last_dash = False
    for ch in value.lower():
        if ch.isalnum():
            chars.append(ch)
            last_dash = False
        elif not last_dash:
            chars.append("-")
            last_dash = True
    slug = "".join(chars).strip("-")
    return slug or "topic"


def ensure_topic(topic: Dict[str, Any]) -> Dict[str, Any]:
    normalized = {
        "id": topic.get("id") or slugify(topic.get("name", "topic")),
        "name": topic.get("name", "").strip() or topic.get("id", "Unnamed topic"),
        "query": topic.get("query", "").strip(),
        "keywords": [str(item).strip() for item in topic.get("keywords", []) if str(item).strip()],
        "frequency": topic.get("frequency", "daily"),
        "importance_threshold": str(topic.get("importance_threshold", "MEDIUM")).upper(),
        "channels": [str(item).strip() for item in topic.get("channels", []) if str(item).strip()],
    }
    if normalized["importance_threshold"] not in IMPORTANCE_ORDER:
        normalized["importance_threshold"] = "MEDIUM"
    return normalized


def finding_hash(title: str, url: str) -> str:
    payload = f"{title.strip().lower()}::{url.strip().lower()}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _pick_first(mapping: Dict[str, Any], keys: Iterable[str], default: Any = None) -> Any:
    for key in keys:
        value = mapping.get(key)
        if value not in (None, ""):
            return value
    return default


def normalize_result(item: Dict[str, Any]) -> Dict[str, Any]:
    published = _pick_first(item, ("published_at", "published", "date", "datetime"))
    return {
        "title": str(_pick_first(item, ("title", "name", "headline"), "Untitled")).strip(),
        "url": str(_pick_first(item, ("url", "link", "href"), "")).strip(),
        "snippet": str(_pick_first(item, ("snippet", "description", "body", "summary"), "")).strip(),
        "source": str(_pick_first(item, ("source", "domain", "site"), "")).strip(),
        "published_at": str(published).strip() if published else "",
    }


def extract_results(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [normalize_result(item) for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("results", "items", "data", "articles"):
            value = payload.get(key)
            if isinstance(value, list):
                return [normalize_result(item) for item in value if isinstance(item, dict)]
        if any(key in payload for key in ("title", "url", "link")):
            return [normalize_result(payload)]
    return []


def _search_attempts(query: str, limit: int) -> List[List[str]]:
    search_path = str(expand_path(os.environ.get("WEB_SEARCH_PLUS_PATH", DEFAULT_WEB_SEARCH_PLUS_PATH)))
    python = sys.executable
    return [
        [python, search_path, "--query", query, "--max-results", str(limit), "--type", "news", "--topic", "news", "--compact"],
        [python, search_path, "--query", query, "--max-results", str(limit), "--type", "search", "--compact"],
        [python, search_path, "--query", query, "--max-results", str(limit)],
    ]


def search_web(query: str, limit: int = 10, verbose: bool = False) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    errors: List[str] = []
    for argv in _search_attempts(query, limit):
        env = os.environ.copy()
        env.setdefault("WSP_CACHE_DIR", str(get_data_dir() / ".wsp-cache"))
        try:
            proc = subprocess.run(
                argv,
                capture_output=True,
                check=False,
                text=True,
                env=env,
            )
        except OSError as exc:
            errors.append(f"failed to execute {' '.join(argv)}: {exc}")
            continue

        if proc.returncode != 0:
            stderr = summarize_error(proc.stderr.strip())
            errors.append(stderr or f"search command exited with {proc.returncode}")
            continue

        stdout = proc.stdout.strip()
        if not stdout:
            return [], None
        try:
            payload = json.loads(stdout)
        except json.JSONDecodeError:
            if verbose:
                errors.append("search output was not valid JSON")
            continue
        return extract_results(payload), None
    error = " | ".join(err for err in errors if err) or None
    return [], error


def summarize_error(stderr: str) -> str:
    if not stderr:
        return ""
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    if not lines:
        return ""
    for line in reversed(lines):
        prefix, _, remainder = line.partition(":")
        if prefix.lower() in {"providerrequesterror", "oserror", "error"} and remainder:
            return remainder.strip()
        if line.lower().startswith("error:"):
            return line.split(":", 1)[1].strip()
    return lines[-1]


def source_quality(source: str, url: str) -> int:
    domain = (source or url).lower()
    trusted = (
        ".gov",
        ".edu",
        "reuters.com",
        "apnews.com",
        "bloomberg.com",
        "ft.com",
        "nature.com",
        "science.org",
        "arxiv.org",
        "openai.com",
        "anthropic.com",
        "deepmind.google",
    )
    middling = (
        "github.com",
        "substack.com",
        "medium.com",
        "techcrunch.com",
        "theverge.com",
        "wired.com",
    )
    if any(token in domain for token in trusted):
        return 3
    if any(token in domain for token in middling):
        return 2
    return 1


def score_finding(topic: Dict[str, Any], result: Dict[str, Any]) -> Dict[str, Any]:
    title = result.get("title", "")
    snippet = result.get("snippet", "")
    haystack = f"{title}\n{snippet}".lower()
    keyword_hits = []
    for keyword in topic.get("keywords", []):
        lowered = keyword.lower()
        if lowered and lowered in haystack:
            keyword_hits.append(keyword)

    score = len(keyword_hits) * 2
    age_days = days_since(result.get("published_at"))
    recency = "unknown"
    if age_days is not None:
        if age_days <= 2:
            score += 3
            recency = "fresh"
        elif age_days <= 7:
            score += 2
            recency = "recent"
        elif age_days <= 30:
            score += 1
            recency = "current"
        else:
            recency = "stale"

    quality = source_quality(result.get("source", ""), result.get("url", ""))
    score += quality

    if len(keyword_hits) >= 3 or score >= 8:
        importance = "HIGH"
    elif len(keyword_hits) >= 1 or score >= 5:
        importance = "MEDIUM"
    else:
        importance = "LOW"

    rationale = []
    if keyword_hits:
        rationale.append(f"keyword hits: {', '.join(keyword_hits[:5])}")
    rationale.append(f"source quality: {quality}/3")
    rationale.append(f"recency: {recency}")
    return {
        "importance": importance,
        "score": score,
        "keyword_hits": keyword_hits,
        "source_quality": quality,
        "recency": recency,
        "rationale": "; ".join(rationale),
    }


def meets_threshold(importance: str, threshold: str) -> bool:
    return IMPORTANCE_ORDER.get(importance, 0) >= IMPORTANCE_ORDER.get(threshold, 0)


def format_finding_line(index: int, finding: Dict[str, Any], include_meta: bool = True) -> str:
    published_at = finding.get("published_at") or "unknown date"
    lines = [
        f"{index}. [{finding['importance']}] {finding['title']}",
        f"   Source: {finding.get('source') or 'Unknown'}",
        f"   Published: {published_at}",
        f"   URL: {finding['url']}",
    ]
    snippet = finding.get("snippet")
    if snippet:
        lines.append(f"   Summary: {snippet}")
    if include_meta:
        lines.append(f"   Why it matters: {finding.get('rationale', 'no scoring details')}")
    return "\n".join(lines)


def format_monitor_output(findings_by_topic: List[Tuple[Dict[str, Any], List[Dict[str, Any]]]]) -> str:
    if not findings_by_topic:
        return "Topic Monitor: no new findings met the configured thresholds."

    lines = [f"Topic Monitor Alert ({isoformat(now_utc())})", ""]
    total = 0
    for topic, findings in findings_by_topic:
        total += len(findings)
        lines.append(f"{topic['name']} ({topic['id']})")
        for idx, finding in enumerate(findings, start=1):
            lines.append(format_finding_line(idx, finding))
        lines.append("")
    lines.append(f"Total findings: {total}")
    return "\n".join(lines).strip()


def format_digest_output(entries: List[Dict[str, Any]], since: datetime) -> str:
    if not entries:
        return f"Topic Monitor Weekly Digest: no MEDIUM or LOW findings since {isoformat(since)}."

    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for entry in entries:
        grouped.setdefault(entry["topic_name"], []).append(entry)

    lines = [f"Topic Monitor Weekly Digest ({isoformat(since)} to {isoformat(now_utc())})", ""]
    for topic_name in sorted(grouped):
        lines.append(topic_name)
        for idx, item in enumerate(grouped[topic_name], start=1):
            lines.append(format_finding_line(idx, item, include_meta=False))
        lines.append("")
    lines.append(f"Digest findings: {len(entries)}")
    return "\n".join(lines).strip()


def prune_seen_findings(seen: Dict[str, Dict[str, Any]], max_age_days: int = 180) -> Dict[str, Dict[str, Any]]:
    cutoff = now_utc() - timedelta(days=max_age_days)
    pruned: Dict[str, Dict[str, Any]] = {}
    for key, value in seen.items():
        first_seen = parse_datetime(value.get("first_seen"))
        if first_seen is None or first_seen >= cutoff:
            pruned[key] = value
    return pruned
