"""Claude Agent SDK orchestrator.

Wires four in-process tools (rss / render / mailer / notion) as an SDK MCP
server, plus the built-in WebSearch / WebFetch tools, and runs a single agent
loop driven by src/prompts/system.md.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from claude_agent_sdk import (
    ClaudeAgentOptions,
    create_sdk_mcp_server,
    query,
    tool,
)

from src.tools import mailer as mailer_tool
from src.tools import notion as notion_tool
from src.tools import render as render_tool
from src.tools import rss as rss_tool

PROMPT_PATH = Path(__file__).resolve().parent / "prompts" / "system.md"
ARCHIVE_DIR = Path(__file__).resolve().parents[1] / "archive"


def _ok(payload: Any) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}]}


@tool(
    "fetch_rss_feeds",
    "Fetch every RSS feed listed in config/sources.yaml and return items published within the past 7 days. Items missing a publish date are excluded.",
    {},
)
async def fetch_rss_feeds(_: dict) -> dict:
    items = rss_tool.fetch_all()
    return _ok({"count": len(items), "items": items})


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


def _load_system_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


async def run(dry_run: bool = False) -> None:
    """Run one full newsletter cycle.

    dry_run: if True, instruct the agent to stop after `render_newsletter`
    and skip send_email / notion_archive.
    """
    tools = [fetch_rss_feeds, render_newsletter, send_email, notion_archive]
    server = create_sdk_mcp_server(name="newsletter", version="1.0.0", tools=tools)

    allowed = [
        "mcp__newsletter__fetch_rss_feeds",
        "mcp__newsletter__render_newsletter",
        "WebSearch",
        "WebFetch",
    ]
    if not dry_run:
        allowed += ["mcp__newsletter__send_email", "mcp__newsletter__notion_archive"]

    options = ClaudeAgentOptions(
        system_prompt=_load_system_prompt(),
        mcp_servers={"newsletter": server},
        allowed_tools=allowed,
        permission_mode="acceptEdits",
    )

    task = (
        "請依 system prompt 描述執行本週週報的完整流程。"
        "本期為自動排程觸發。"
        + (" 注意：dry-run 模式，渲染完成後即停止，不要呼叫 send_email 或 notion_archive。"
           if dry_run else "")
    )

    async for message in query(prompt=task, options=options):
        print(message, flush=True)
