"""Claude Agent SDK orchestrator.

Wires the in-process tools as an SDK MCP server, plus the built-in
WebSearch / WebFetch tools, and runs a single agent loop.

Two modes share one tool server but use different prompts and allowed tools:
  weekly — src/prompts/system.md → HTML email + Notion archive
  daily  — src/prompts/daily.md  → plain-text LINE push + history record
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from claude_agent_sdk import (
    ClaudeAgentOptions,
    create_sdk_mcp_server,
    query,
    tool,
)

from src.tools import history as history_tool
from src.tools import line as line_tool
from src.tools import linkcheck as linkcheck_tool
from src.tools import mailer as mailer_tool
from src.tools import notion as notion_tool
from src.tools import render as render_tool
from src.tools import rss as rss_tool

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
ARCHIVE_DIR = Path(__file__).resolve().parents[1] / "archive"


def _ok(payload: Any) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}]}


@tool(
    "fetch_rss_feeds",
    "Fetch every RSS feed listed in config/sources.yaml and return items published within "
    "the past `lookback_days` days (default 7; the daily digest uses 2). Items missing a "
    "publish date are excluded. If `exclude_sent_days` > 0, items whose URL was already "
    "sent within that many days (per data/history.jsonl) are filtered out before returning.",
    {"lookback_days": int, "exclude_sent_days": int},
)
async def fetch_rss_feeds(args: dict) -> dict:
    lookback = args.get("lookback_days") or 7
    exclude_days = args.get("exclude_sent_days") or 0
    items = rss_tool.fetch_all(lookback_days=lookback)
    if exclude_days > 0:
        sent = history_tool.sent_url_norms(exclude_days)
        before = len(items)
        items = [i for i in items if history_tool.normalize_url(i["link"]) not in sent]
        return _ok({"count": len(items), "filtered_as_already_sent": before - len(items), "items": items})
    return _ok({"count": len(items), "items": items})


@tool(
    "get_recent_history",
    "Return every item already sent in the daily LINE digest within the past `days` days "
    "(default 14), newest first: sent_date / category_id / title / url / summary. "
    "Use this as the dedup reference — never repeat a story on this list.",
    {"days": int},
)
async def get_recent_history(args: dict) -> dict:
    days = args.get("days") or history_tool.DEFAULT_WINDOW_DAYS
    entries = history_tool.load_recent(days)
    return _ok({"count": len(entries), "days": days, "items": entries})


@tool(
    "validate_links",
    "Fetch each URL for real (redirects followed) and classify it. Returns per-URL "
    "{url, verdict, publishable, status, final_url, publish_url}. verdict is 'ok' "
    "(server served the page), 'bot_blocked' (401/403/405/429 — the URL is real and works "
    "in a browser, only automated clients are refused, so it is still publishable), or "
    "'broken' (404/410/5xx or connection error — must not be published). Every URL in the "
    "published message MUST pass through this tool; publish the returned publish_url verbatim.",
    {"urls": list},
)
async def validate_links(args: dict) -> dict:
    results = linkcheck_tool.validate(args["urls"])
    return _ok(
        {
            "results": results,
            "broken": [r["url"] for r in results if r["verdict"] == "broken"],
            "bot_blocked": [r["url"] for r in results if r["verdict"] == "bot_blocked"],
        }
    )


@tool(
    "render_daily_text",
    "Render the plain-text daily LINE digest from a structured payload "
    "(date / total_count / categories[].items[]{title,summary,url}). Returns the text and "
    "writes it to archive/daily/YYYY-MM-DD.txt.",
    {"payload": dict},
)
async def render_daily_text(args: dict) -> dict:
    payload = args["payload"]
    text = render_tool.render_daily(payload)

    daily_dir = ARCHIVE_DIR / "daily"
    daily_dir.mkdir(parents=True, exist_ok=True)
    stamp = payload.get("date", "").replace(".", "-") or date.today().isoformat()
    archive_path = daily_dir / f"{stamp}.txt"
    archive_path.write_text(text, encoding="utf-8")

    return _ok({"text": text, "chars": len(text), "archive_path": str(archive_path)})


@tool(
    "send_line",
    "Push the rendered daily digest text to LINE via the Messaging API "
    "(target/mode from config/recipients.yaml + env vars).",
    {"text": str},
)
async def send_line(args: dict) -> dict:
    return _ok(line_tool.send(args["text"]))


@tool(
    "record_history",
    "Append the items just published to data/history.jsonl so tomorrow's run can dedup "
    "against them. items: [{category_id, title, url, summary}]. Call this exactly once, "
    "after send_line succeeds.",
    {"items": list},
)
async def record_history(args: dict) -> dict:
    return _ok(history_tool.record(args["items"]))


@tool(
    "render_newsletter",
    "Render the final HTML email from a structured payload. Returns the HTML string and writes it to archive/YYYY-MM-DD.html.",
    {"payload": dict},
)
async def render_newsletter(args: dict) -> dict:
    payload = args["payload"]
    html = render_tool.render(payload)

    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    date_range = payload.get("date_range", "unknown")
    end_part = date_range.split("—")[-1].strip().replace(".", "-")
    issue_no = payload.get("issue_no", 0)
    filename = f"{end_part}_issue-{issue_no:03d}.html"
    archive_path = ARCHIVE_DIR / filename
    archive_path.write_text(html, encoding="utf-8")

    return _ok({"html": html, "archive_path": str(archive_path)})


@tool(
    "send_email",
    "Send the rendered HTML newsletter via Gmail SMTP to recipients in config/recipients.yaml.",
    {"subject": str, "html_body": str},
)
async def send_email(args: dict) -> dict:
    result = mailer_tool.send(subject=args["subject"], html_body=args["html_body"])
    return _ok(result)


@tool(
    "notion_archive",
    "Archive this week's issue into the configured Notion database.",
    {
        "issue_no": int,
        "date_range": str,
        "total_count": int,
        "html_body": str,
        "summary_md": str,
    },
)
async def notion_archive(args: dict) -> dict:
    result = notion_tool.archive(
        issue_no=args["issue_no"],
        date_range=args["date_range"],
        total_count=args["total_count"],
        html_body=args["html_body"],
        summary_md=args["summary_md"],
    )
    return _ok(result)


def _load_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def _daily_config(dry_run: bool) -> tuple[str, list[str], str]:
    allowed = [
        "mcp__newsletter__fetch_rss_feeds",
        "mcp__newsletter__get_recent_history",
        "mcp__newsletter__validate_links",
        "mcp__newsletter__render_daily_text",
        "WebSearch",
        "WebFetch",
    ]
    if not dry_run:
        allowed += ["mcp__newsletter__send_line", "mcp__newsletter__record_history"]

    task = (
        f"請依 system prompt 描述執行今日（{date.today().isoformat()}）每日快訊的完整流程。"
        "本次為自動排程觸發。"
        + (
            " 注意：dry-run 模式，render_daily_text 完成後即停止，"
            "不要呼叫 send_line 或 record_history。"
            if dry_run
            else ""
        )
    )
    return _load_prompt("daily.md"), allowed, task


def _weekly_config(dry_run: bool) -> tuple[str, list[str], str]:
    allowed = [
        "mcp__newsletter__fetch_rss_feeds",
        "mcp__newsletter__render_newsletter",
        "WebSearch",
        "WebFetch",
    ]
    if not dry_run:
        allowed += ["mcp__newsletter__send_email", "mcp__newsletter__notion_archive"]

    task = (
        "請依 system prompt 描述執行本週週報的完整流程。"
        "本期為自動排程觸發。"
        + (
            " 注意：dry-run 模式，渲染完成後即停止，不要呼叫 send_email 或 notion_archive。"
            if dry_run
            else ""
        )
    )
    return _load_prompt("system.md"), allowed, task


async def run(mode: str = "daily", dry_run: bool = False) -> None:
    """Run one full cycle in the given mode.

    mode: "daily" (LINE digest) or "weekly" (HTML email newsletter).
    dry_run: stop after rendering — no LINE push / email / Notion / history write.
    """
    tools = [
        fetch_rss_feeds,
        get_recent_history,
        validate_links,
        render_daily_text,
        send_line,
        record_history,
        render_newsletter,
        send_email,
        notion_archive,
    ]
    server = create_sdk_mcp_server(name="newsletter", version="1.0.0", tools=tools)

    if mode == "daily":
        system_prompt, allowed, task = _daily_config(dry_run)
    elif mode == "weekly":
        system_prompt, allowed, task = _weekly_config(dry_run)
    else:
        raise ValueError(f"unknown mode: {mode!r} (expected daily | weekly)")

    options = ClaudeAgentOptions(
        system_prompt=system_prompt,
        mcp_servers={"newsletter": server},
        allowed_tools=allowed,
        permission_mode="acceptEdits",
    )

    async for message in query(prompt=task, options=options):
        print(message, flush=True)
