#!/usr/bin/env python3
"""Shared helpers for the Hermes topic monitor scripts."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlparse

UTC = timezone.utc
IMPORTANCE_ORDER = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}
DEFAULT_WEB_SEARCH_PLUS_PATH = "~/.hermes/plugins/web-search-plus/search.py"
DEFAULT_SETTINGS = {
    "digest_day": "monday",
    "digest_time": "09:00",
    "max_alerts_per_day": 20,
    "max_alerts_per_topic_per_day": 5,
    "deduplication_window_hours": 168,
    "quiet_hours": None,
    "learning_enabled": False,
}
THRESHOLD_SCORES = {"LOW": 0.4, "MEDIUM": 0.6, "HIGH": 0.8}
ALERT_CONDITION_PATTERNS = {
    "model_release": [
        re.compile(r"\b(?:released?|launch(?:ed)?|announce(?:d|ment)|introduc(?:ed|es?)|debut(?:ed)?)\b.{0,40}\bmodel\b", re.IGNORECASE),
        re.compile(r"\b(?:gpt|claude|gemini|llama|mistral|model)\s*(?:[- ]?\d+(?:\.\d+)*)?\b.{0,30}\b(?:release|launch|available)\b", re.IGNORECASE),
    ],
    "price_change": [
        re.compile(r"\b(?:price|pricing|cost|subscription|plan)s?\b.{0,40}\b(?:up|down|increase(?:d)?|decrease(?:d)?|raise(?:d)?|cut|drop(?:ped)?)\b.{0,20}\b(\d{2,3})\s*%", re.IGNORECASE),
        re.compile(r"\b(\d{2,3})\s*%\b.{0,30}\b(?:price|pricing|cost|subscription|plan)s?\b", re.IGNORECASE),
    ],
    "patch_version": [
        re.compile(r"\b(?:v|version\s*)\d+\.\d+\.\d+\b", re.IGNORECASE),
        re.compile(r"\bpatch(?:ed|ing)?\b", re.IGNORECASE),
    ],
    "critical_cve": [
        re.compile(r"\bCVE-\d{4}-\d{4,7}\b", re.IGNORECASE),
        re.compile(r"\bcritical\b.{0,20}\b(?:vulnerability|cve|security)\b", re.IGNORECASE),
    ],
    "zero_day": [
        re.compile(r"\bzero[ -]?day\b", re.IGNORECASE),
        re.compile(r"\bin the wild\b.{0,20}\b(?:exploit|exploitation)\b", re.IGNORECASE),
    ],
    "funding_round": [
        re.compile(r"\b(?:raised|secures?|closed)\b.{0,40}\b(?:seed|series [a-f]|funding|investment)\b", re.IGNORECASE),
        re.compile(r"\bfunding round\b", re.IGNORECASE),
    ],
    "acquisition": [
        re.compile(r"\b(?:acquire[ds]?|acquisition|buys?|bought|merger)\b", re.IGNORECASE),
    ],
    "product_launch": [
        re.compile(r"\b(?:launch(?:ed)?|unveil(?:ed)?|introduc(?:ed|es?)|debut(?:ed)?)\b.{0,40}\b(?:platform|product|service|feature|tool|app)\b", re.IGNORECASE),
    ],
}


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


def get_state_path() -> Path:
    return get_data_dir() / "state.json"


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
    config = read_json(get_config_path(), {"topics": [], "settings": dict(DEFAULT_SETTINGS)})
    topics = config.get("topics")
    if not isinstance(topics, list):
        config["topics"] = []
    config["settings"] = ensure_settings(config.get("settings"))
    config["topics"] = [ensure_topic(topic) for topic in config["topics"] if isinstance(topic, dict)]
    return config


def save_config(config: Dict[str, Any]) -> None:
    if "topics" not in config or not isinstance(config["topics"], list):
        raise ValueError("config must contain a topics list")
    config["settings"] = ensure_settings(config.get("settings"))
    config["topics"] = [ensure_topic(topic) for topic in config["topics"]]
    write_json(get_config_path(), config)


def load_state() -> Dict[str, Any]:
    state = read_json(get_state_path(), {})
    return ensure_state(state if isinstance(state, dict) else {})


def save_state(state: Dict[str, Any]) -> None:
    write_json(get_state_path(), ensure_state(state))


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
        "context": str(topic.get("context", "")).strip(),
        "alert_on": [str(item).strip() for item in topic.get("alert_on", []) if str(item).strip() in ALERT_CONDITION_PATTERNS],
        "ignore_sources": [str(item).strip().lower() for item in topic.get("ignore_sources", []) if str(item).strip()],
        "boost_sources": [str(item).strip().lower() for item in topic.get("boost_sources", []) if str(item).strip()],
    }
    if normalized["importance_threshold"] not in IMPORTANCE_ORDER:
        normalized["importance_threshold"] = "MEDIUM"
    if normalized["frequency"] not in {"hourly", "daily", "weekly"}:
        normalized["frequency"] = "daily"
    return normalized


def ensure_settings(settings: Any) -> Dict[str, Any]:
    current = settings if isinstance(settings, dict) else {}
    normalized = dict(DEFAULT_SETTINGS)
    normalized["digest_day"] = str(current.get("digest_day", DEFAULT_SETTINGS["digest_day"])).strip().lower() or DEFAULT_SETTINGS["digest_day"]
    normalized["digest_time"] = str(current.get("digest_time", DEFAULT_SETTINGS["digest_time"])).strip() or DEFAULT_SETTINGS["digest_time"]
    normalized["max_alerts_per_day"] = _coerce_non_negative_int(current.get("max_alerts_per_day"), DEFAULT_SETTINGS["max_alerts_per_day"])
    normalized["max_alerts_per_topic_per_day"] = _coerce_non_negative_int(
        current.get("max_alerts_per_topic_per_day"), DEFAULT_SETTINGS["max_alerts_per_topic_per_day"]
    )
    normalized["deduplication_window_hours"] = _coerce_non_negative_int(
        current.get("deduplication_window_hours"), DEFAULT_SETTINGS["deduplication_window_hours"]
    )
    quiet_hours = current.get("quiet_hours")
    normalized["quiet_hours"] = ensure_quiet_hours(quiet_hours)
    normalized["learning_enabled"] = bool(current.get("learning_enabled", DEFAULT_SETTINGS["learning_enabled"]))
    return normalized


def ensure_state(state: Dict[str, Any]) -> Dict[str, Any]:
    today = now_utc().date().isoformat()
    current_day = str(state.get("date") or today)
    if current_day != today:
        return {"date": today, "alerts_today": 0, "alerts_per_topic_today": {}}
    per_topic = state.get("alerts_per_topic_today")
    if not isinstance(per_topic, dict):
        per_topic = {}
    normalized_counts = {}
    for key, value in per_topic.items():
        normalized_counts[str(key)] = _coerce_non_negative_int(value, 0)
    return {
        "date": today,
        "alerts_today": _coerce_non_negative_int(state.get("alerts_today"), 0),
        "alerts_per_topic_today": normalized_counts,
    }


def _coerce_non_negative_int(value: Any, default: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(parsed, 0)


def ensure_quiet_hours(value: Any) -> Optional[Dict[str, str]]:
    if not isinstance(value, dict):
        return None
    start = str(value.get("start") or "").strip()
    end = str(value.get("end") or "").strip()
    if not (_valid_hhmm(start) and _valid_hhmm(end)):
        return None
    return {"start": start, "end": end}


def _valid_hhmm(value: str) -> bool:
    if len(value) != 5 or value[2] != ":":
        return False
    hours, minutes = value.split(":", 1)
    if not (hours.isdigit() and minutes.isdigit()):
        return False
    return 0 <= int(hours) <= 23 and 0 <= int(minutes) <= 59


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
        results = extract_results(payload)
        if results:
            return results, None
        if verbose:
            errors.append("search returned valid JSON but no extractable results")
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


def get_result_domain(source: str, url: str) -> str:
    candidate = (source or "").strip().lower()
    if candidate and "://" not in candidate and "/" not in candidate:
        return candidate.lstrip(".")
    parsed = urlparse(url or candidate)
    domain = (parsed.netloc or parsed.path or "").lower()
    if domain.startswith("www."):
        domain = domain[4:]
    return domain


def domain_matches(domain: str, patterns: Iterable[str]) -> bool:
    for pattern in patterns:
        item = str(pattern).strip().lower().lstrip(".")
        if not item:
            continue
        if domain == item or domain.endswith("." + item):
            return True
    return False


def source_quality(source: str, url: str, boost_sources: Optional[Iterable[str]] = None) -> float:
    domain = get_result_domain(source, url)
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
    score = 0.3
    if any(token in domain for token in trusted):
        score = 1.0
    elif any(token in domain for token in middling):
        score = 0.7
    if boost_sources and domain_matches(domain, boost_sources):
        score += 0.3
    return min(score, 1.0)


def freshness_score(published_at: Optional[str]) -> Tuple[float, str]:
    age_days = days_since(published_at)
    if age_days is None:
        return 0.4, "unknown"
    if age_days <= 1:
        return 1.0, "fresh"
    if age_days <= 3:
        return 0.85, "recent"
    if age_days <= 7:
        return 0.65, "current"
    if age_days <= 30:
        return 0.35, "aging"
    return 0.1, "stale"


def keyword_match_score(keywords: Iterable[str], haystack: str) -> Tuple[float, List[str], Optional[str]]:
    positive_keywords = []
    keyword_hits: List[str] = []
    for keyword in keywords:
        cleaned = str(keyword).strip()
        if not cleaned:
            continue
        if cleaned.startswith("-"):
            negative = cleaned[1:].strip().lower()
            if negative and negative in haystack:
                return 0.0, [], cleaned
            continue
        positive_keywords.append(cleaned)
        if cleaned.lower() in haystack:
            keyword_hits.append(cleaned)
    if not positive_keywords:
        return 0.5, keyword_hits, None
    return min(len(keyword_hits) / float(len(positive_keywords)), 1.0), keyword_hits, None


def detect_alert_conditions(text: str, alert_on: Iterable[str]) -> List[str]:
    matches: List[str] = []
    for condition in alert_on:
        patterns = ALERT_CONDITION_PATTERNS.get(condition, [])
        for pattern in patterns:
            match = pattern.search(text)
            if not match:
                continue
            if condition == "price_change":
                percent = None
                for group in match.groups():
                    if group and str(group).isdigit():
                        percent = int(group)
                        break
                if percent is None or percent <= 10:
                    continue
            matches.append(condition)
            break
    return matches


def importance_from_score(score: float) -> str:
    if score >= THRESHOLD_SCORES["HIGH"]:
        return "HIGH"
    if score >= THRESHOLD_SCORES["MEDIUM"]:
        return "MEDIUM"
    return "LOW"


def score_finding(topic: Dict[str, Any], result: Dict[str, Any]) -> Dict[str, Any]:
    title = result.get("title", "")
    snippet = result.get("snippet", "")
    haystack = f"{title}\n{snippet}".lower()
    domain = get_result_domain(result.get("source", ""), result.get("url", ""))
    keyword_score, keyword_hits, negative_match = keyword_match_score(topic.get("keywords", []), haystack)
    if negative_match:
        return {
            "importance": "LOW",
            "score": 0.0,
            "keyword_hits": [],
            "source_quality": 0.0,
            "recency": "blocked",
            "domain": domain,
            "alert_matches": [],
            "ignored": False,
            "rationale": "blocked by negative keyword match: {0}".format(negative_match),
        }

    if domain_matches(domain, topic.get("ignore_sources", [])):
        return {
            "importance": "LOW",
            "score": 0.0,
            "keyword_hits": keyword_hits,
            "source_quality": 0.0,
            "recency": "ignored",
            "domain": domain,
            "alert_matches": [],
            "ignored": True,
            "rationale": "ignored source domain: {0}".format(domain or "unknown"),
        }

    freshness, recency = freshness_score(result.get("published_at"))
    quality = source_quality(result.get("source", ""), result.get("url", ""), topic.get("boost_sources", []))
    alert_matches = detect_alert_conditions(f"{title}\n{snippet}", topic.get("alert_on", []))
    alert_score = 1.0 if alert_matches else 0.0
    # If no alert_on conditions configured, redistribute alert weight to keyword signal
    if topic.get("alert_on"):
        score = round((keyword_score * 0.3) + (freshness * 0.2) + (quality * 0.2) + (alert_score * 0.3), 4)
    else:
        score = round((keyword_score * 0.6) + (freshness * 0.2) + (quality * 0.2), 4)
    importance = importance_from_score(score)
    rationale = []
    if keyword_hits:
        rationale.append(f"keyword hits: {', '.join(keyword_hits[:5])}")
    if topic.get("alert_on"):
        if alert_matches:
            rationale.append(f"alert conditions: {', '.join(alert_matches)}")
        else:
            rationale.append("alert conditions: none matched")
    rationale.append(f"source quality: {quality:.2f}/1.00")
    rationale.append(f"freshness: {recency}")
    rationale.append(f"weighted score: {score:.2f}")
    return {
        "importance": importance,
        "score": score,
        "keyword_hits": keyword_hits,
        "source_quality": quality,
        "recency": recency,
        "domain": domain,
        "alert_matches": alert_matches,
        "ignored": False,
        "rationale": "; ".join(rationale),
    }


def meets_threshold(importance: str, threshold: str) -> bool:
    """Return True if importance label meets or exceeds the threshold label."""
    return IMPORTANCE_ORDER.get(str(importance).upper(), 0) >= IMPORTANCE_ORDER.get(str(threshold).upper(), 0)


def format_finding_line(index: int, finding: Dict[str, Any], include_meta: bool = True) -> str:
    published_at = finding.get("published_at") or "unknown date"
    delivery_status = finding.get("delivery_status")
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
    if delivery_status and delivery_status != "delivered":
        lines.append(f"   Delivery: {delivery_status}")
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


def prune_seen_findings(seen: Dict[str, Dict[str, Any]], max_age_hours: int = 180 * 24) -> Dict[str, Dict[str, Any]]:
    cutoff = now_utc() - timedelta(hours=max_age_hours)
    pruned: Dict[str, Dict[str, Any]] = {}
    for key, value in seen.items():
        first_seen = parse_datetime(value.get("first_seen"))
        if first_seen is None or first_seen >= cutoff:
            pruned[key] = value
    return pruned


def should_deliver_now(quiet_hours: Optional[Dict[str, str]], current: Optional[datetime] = None) -> bool:
    if not quiet_hours:
        return True
    current_time = (current or now_utc()).astimezone(UTC).time()
    start = _parse_hhmm(quiet_hours["start"])
    end = _parse_hhmm(quiet_hours["end"])
    if start == end:
        return False
    if start < end:
        return not (start <= current_time < end)
    return not (current_time >= start or current_time < end)


def _parse_hhmm(value: str) -> Any:
    hours, minutes = value.split(":", 1)
    return datetime(2000, 1, 1, int(hours), int(minutes), tzinfo=UTC).time()
