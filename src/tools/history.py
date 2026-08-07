"""Sent-item history — the agent's memory and dedup source.

Every item published to LINE is appended to data/history.jsonl (one JSON object
per line, committed back to the repo by CI). Before each daily run the agent
loads the recent window so it never repeats a story, and the RSS collector uses
`sent_url_norms()` to hard-filter already-sent links before the LLM sees them.

URL normalisation strips tracking params / fragments / www. so the same article
reached via different share links still counts as a duplicate.
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

HISTORY_PATH = Path(__file__).resolve().parents[2] / "data" / "history.jsonl"
DEFAULT_WINDOW_DAYS = 14

_TRACKING_PARAMS = {"fbclid", "gclid", "igshid", "mc_cid", "mc_eid", "cmpid", "ref"}


def normalize_url(url: str) -> str:
    """Canonical form used only for duplicate comparison (never published)."""
    parts = urlsplit(url.strip())
    scheme = "https" if parts.scheme == "http" else parts.scheme
    netloc = parts.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = parts.path.rstrip("/")
    query_pairs = sorted(
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS
    )
    return urlunsplit((scheme, netloc, path, urlencode(query_pairs), ""))


def load_recent(days: int = DEFAULT_WINDOW_DAYS) -> list[dict[str, Any]]:
    """Return history entries sent within the past `days` days, newest first."""
    if not HISTORY_PATH.exists():
        return []
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    entries: list[dict[str, Any]] = []
    with HISTORY_PATH.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if entry.get("sent_date", "") >= cutoff:
                entries.append(entry)
    entries.sort(key=lambda e: e.get("sent_date", ""), reverse=True)
    return entries


def sent_url_norms(days: int = DEFAULT_WINDOW_DAYS) -> set[str]:
    return {e["url_norm"] for e in load_recent(days) if e.get("url_norm")}


def is_duplicate(url: str, days: int = DEFAULT_WINDOW_DAYS) -> bool:
    return normalize_url(url) in sent_url_norms(days)


def record(items: list[dict[str, Any]], sent_date: str | None = None) -> dict[str, Any]:
    """Append published items to the history file.

    Each item needs at least title + url; category_id / summary are kept for
    the weekly digest and human inspection.
    """
    stamp = sent_date or date.today().isoformat()
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with HISTORY_PATH.open("a", encoding="utf-8") as f:
        for item in items:
            entry = {
                "sent_date": stamp,
                "category_id": item.get("category_id", ""),
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "url_norm": normalize_url(item.get("url", "")),
                "summary": item.get("summary", ""),
            }
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return {"status": "recorded", "count": len(items), "sent_date": stamp}


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description="Inspect sent-item history")
    p.add_argument("--recent", type=int, default=DEFAULT_WINDOW_DAYS, metavar="DAYS")
    args = p.parse_args()
    recent = load_recent(args.recent)
    print(f"{len(recent)} items sent in past {args.recent} days", file=sys.stderr)
    print(json.dumps(recent, indent=2, ensure_ascii=False))
