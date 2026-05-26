"""CLI entry point for the weekly newsletter run.

Usage:
  python -m src.main                # full run: search → render → send → archive
  python -m src.main --dry-run      # search → render only, no email, no Notion
"""

from __future__ import annotations

import argparse
import asyncio

from src.agent import run


def main() -> None:
    parser = argparse.ArgumentParser(description="AI 趨勢週報 — weekly run")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="render HTML only, skip email + Notion archive",
    )
    args = parser.parse_args()

    asyncio.run(run(dry_run=args.dry_run))


if __name__ == "__main__":
    main()
