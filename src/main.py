"""CLI entry point.

Usage:
  python -m src.main                        # daily run: history → fetch → LINE push → record
  python -m src.main --mode daily --dry-run # render text only, no LINE push, no history write
  python -m src.main --mode weekly          # weekly run: fetch → render → email → Notion
  python -m src.main --mode weekly --dry-run
"""

from __future__ import annotations

import argparse
import asyncio

from src.agent import run


def main() -> None:
    parser = argparse.ArgumentParser(description="AI 新聞 agent — 每日 LINE 快訊 / 每週 email 週報")
    parser.add_argument(
        "--mode",
        choices=["daily", "weekly"],
        default="daily",
        help="daily = LINE digest (default), weekly = HTML email newsletter",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="render only — skip LINE push / email / Notion / history write",
    )
    args = parser.parse_args()

    asyncio.run(run(mode=args.mode, dry_run=args.dry_run))


if __name__ == "__main__":
    main()
