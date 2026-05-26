"""Notion archive writer.

Creates one page per issue in the target database. Database schema (must be set
up manually before first run, see README):

    Title      (title)   — issue title, e.g. "第 1 期 2026.04.28 — 05.04"
    Issue No   (number)  — issue number
    Date Range (rich_text)
    Total      (number)  — total item count
    Status     (select)  — "已寄送" / "待審閱"
"""

from __future__ import annotations

import os
from typing import Any

from notion_client import Client


def archive(
    issue_no: int,
    date_range: str,
    total_count: int,
    html_body: str,
    summary_md: str,
) -> dict:
    """Write a new page representing this week's issue."""
    token = os.environ["NOTION_TOKEN"]
    database_id = os.environ["NOTION_DATABASE_ID"]
    client = Client(auth=token)

    title = f"第 {issue_no} 期 {date_range}"

    properties: dict[str, Any] = {
        "Title": {"title": [{"text": {"content": title}}]},
        "Issue No": {"number": issue_no},
        "Date Range": {"rich_text": [{"text": {"content": date_range}}]},
        "Total": {"number": total_count},
        "Status": {"select": {"name": "已寄送"}},
    }

    children = [
        {
            "object": "block",
            "type": "heading_2",
            "heading_2": {"rich_text": [{"text": {"content": "Markdown 摘要"}}]},
        },
        {
            "object": "block",
            "type": "code",
            "code": {
                "rich_text": [{"text": {"content": summary_md[:1900]}}],
                "language": "markdown",
            },
        },
        {
            "object": "block",
            "type": "heading_2",
            "heading_2": {"rich_text": [{"text": {"content": "HTML 原始碼"}}]},
        },
        {
            "object": "block",
            "type": "code",
            "code": {
                "rich_text": [{"text": {"content": html_body[:1900]}}],
                "language": "html",
            },
        },
    ]

    page = client.pages.create(
        parent={"database_id": database_id},
        properties=properties,
        children=children,
    )
    return {"status": "archived", "page_id": page["id"], "title": title}


if __name__ == "__main__":
    import argparse
    from datetime import date

    p = argparse.ArgumentParser()
    p.add_argument("--test", action="store_true")
    args = p.parse_args()
    if args.test:
        out = archive(
            issue_no=0,
            date_range=f"{date.today().isoformat()} (smoke test)",
            total_count=0,
            html_body="<p>smoke test</p>",
            summary_md="# smoke test\n\nno content",
        )
        print(out)
