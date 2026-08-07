"""Renders the newsletter HTML from a structured payload using Jinja2."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "templates"


def render(payload: dict[str, Any]) -> str:
    """Render newsletter HTML.

    payload shape (matches what the Claude agent produces):
        {
          "issue_no": int,
          "date_range": "2026.04.28 — 05.04",
          "subject": str,
          "total_count": int,
          "categories": [
            {
              "id": "tech_giants",
              "name": "技術與巨頭動態",
              "icon": "🧠",
              "items": [
                {
                  "date": "2026.04.27",
                  "title": "...",
                  "event": "2-3 句白話事件",
                  "insight": "1 句有立場的洞察",
                  "insight_pending": false,
                  "social_url": null,
                  "source_label": "OpenAI 官方",
                  "source_url": "https://..."
                }
              ]
            }
          ]
        }
    """
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=select_autoescape(["html", "j2"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    template = env.get_template("newsletter.html.j2")
    return template.render(**payload)


def render_daily(payload: dict[str, Any]) -> str:
    """Render the plain-text daily LINE digest.

    payload shape:
        {
          "date": "2026.08.07",
          "total_count": 6,
          "categories": [
            {
              "id": "tech_giants",
              "name": "技術與巨頭動態",
              "icon": "🧠",
              "items": [
                {"title": "...", "summary": "一句話摘要", "url": "https://..."}
              ]
            }
          ]
        }
    """
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=False,  # plain text for LINE, no HTML escaping
        trim_blocks=True,
        lstrip_blocks=True,
    )
    template = env.get_template("daily_line.txt.j2")
    return template.render(**payload).strip() + "\n"


if __name__ == "__main__":
    sample = {
        "issue_no": 1,
        "date_range": "2026.04.28 — 05.04",
        "subject": "【AI 趨勢週報】第 1 期｜測試渲染",
        "total_count": 1,
        "categories": [
            {
                "id": "tech_giants",
                "name": "技術與巨頭動態",
                "icon": "🧠",
                "items": [
                    {
                        "date": "2026.04.27",
                        "title": "測試標題",
                        "event": "這是一段示範事件描述，含關鍵數字 100%。",
                        "insight": "示範洞察：模板渲染正常運作。",
                        "insight_pending": False,
                        "social_url": None,
                        "source_label": "Test Source",
                        "source_url": "https://example.com",
                    }
                ],
            }
        ],
    }
    out = render(sample)
    Path("archive/_render_test.html").parent.mkdir(parents=True, exist_ok=True)
    Path("archive/_render_test.html").write_text(out, encoding="utf-8")
    print("wrote archive/_render_test.html")
