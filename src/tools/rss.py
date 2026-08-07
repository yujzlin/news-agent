"""RSS feed collector.

Fetches every feed listed in config/sources.yaml in parallel, normalises items,
and filters to those published within the lookback window (7 days for the
weekly newsletter, 2 days for the daily LINE digest). Items missing a publish
date are dropped (filtering rule #1 from request-description.md).
"""

from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import feedparser
import yaml
from dateutil import parser as date_parser

CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "sources.yaml"
LOOKBACK_DAYS = 7
FETCH_TIMEOUT = 15  # seconds per feed


@dataclass
class FeedItem:
    category_id: str
    category_name: str
    title: str
    link: str
    summary: str
    published: str  # ISO8601
    source_feed: str


def _load_sources() -> list[dict[str, Any]]:
    with CONFIG_PATH.open(encoding="utf-8") as f:
        return yaml.safe_load(f)["categories"]


def _parse_published(entry: Any) -> datetime | None:
    for key in ("published", "updated", "created"):
        raw = entry.get(key)
        if not raw:
            continue
        try:
            dt = date_parser.parse(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except (ValueError, TypeError):
            continue
    return None


def _fetch_one(category: dict[str, Any], feed_url: str, cutoff: datetime) -> list[FeedItem]:
    parsed = feedparser.parse(feed_url, request_headers={"User-Agent": "news-agent/1.0"})
    items: list[FeedItem] = []
    for entry in parsed.entries:
        published = _parse_published(entry)
        if published is None or published < cutoff:
            continue
        items.append(
            FeedItem(
                category_id=category["id"],
                category_name=category["name"],
                title=entry.get("title", "").strip(),
                link=entry.get("link", "").strip(),
                summary=(entry.get("summary") or entry.get("description") or "").strip(),
                published=published.isoformat(),
                source_feed=feed_url,
            )
        )
    return items


def fetch_all(lookback_days: int = LOOKBACK_DAYS) -> list[dict[str, Any]]:
    """Return all RSS items from the past `lookback_days` days across every category."""
    categories = _load_sources()
    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)

    jobs: list[tuple[dict[str, Any], str]] = []
    for cat in categories:
        for url in cat.get("rss", []) or []:
            jobs.append((cat, url))

    results: list[FeedItem] = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(_fetch_one, cat, url, cutoff): url for cat, url in jobs}
        for fut in as_completed(futures):
            try:
                results.extend(fut.result())
            except Exception as exc:  # noqa: BLE001
                print(f"[rss] failed {futures[fut]}: {exc}", file=sys.stderr)

    results.sort(key=lambda i: i.published, reverse=True)
    return [asdict(i) for i in results]


if __name__ == "__main__":
    import json

    items = fetch_all()
    print(f"Fetched {len(items)} items from past {LOOKBACK_DAYS} days")
    print(json.dumps(items[:5], indent=2, ensure_ascii=False))
