"""LINE Messaging API sender.

Pushes the daily digest as text messages via a LINE Official Account channel.

Env vars:
  LINE_CHANNEL_ACCESS_TOKEN  long-lived channel access token
  LINE_TARGET_ID             user / group / room ID (required for mode: push)

config/recipients.yaml `line.mode` selects the delivery mode:
  push       send to the single LINE_TARGET_ID           (default)
  broadcast  send to every friend of the official account

A text message is capped at 5000 chars and one API call carries at most 5
messages, so long digests are split on paragraph boundaries automatically.
"""

from __future__ import annotations

import os
from pathlib import Path

import requests
import yaml

CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "recipients.yaml"
API_BASE = "https://api.line.me/v2/bot/message"
MAX_MESSAGE_CHARS = 4900  # LINE hard limit is 5000; keep headroom
MAX_MESSAGES_PER_PUSH = 5
TIMEOUT = 15


def _load_mode() -> str:
    with CONFIG_PATH.open(encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    return (cfg.get("line") or {}).get("mode", "push")


def _split_text(text: str, limit: int = MAX_MESSAGE_CHARS) -> list[str]:
    """Split on blank-line boundaries so items stay intact; hard-split as last resort."""
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    current = ""
    for para in text.split("\n\n"):
        while len(para) > limit:  # single paragraph longer than a message
            chunks.append(para[:limit])
            para = para[limit:]
        candidate = f"{current}\n\n{para}" if current else para
        if len(candidate) > limit:
            chunks.append(current)
            current = para
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks


def send(text: str) -> dict:
    """Push `text` to LINE. Returns delivery summary."""
    token = os.environ["LINE_CHANNEL_ACCESS_TOKEN"]
    mode = _load_mode()

    chunks = _split_text(text)
    if len(chunks) > MAX_MESSAGES_PER_PUSH:
        raise ValueError(
            f"digest needs {len(chunks)} messages (> {MAX_MESSAGES_PER_PUSH}); shorten the content"
        )

    body: dict = {"messages": [{"type": "text", "text": c} for c in chunks]}
    if mode == "push":
        body["to"] = os.environ["LINE_TARGET_ID"]
        endpoint = f"{API_BASE}/push"
    elif mode == "broadcast":
        endpoint = f"{API_BASE}/broadcast"
    else:
        raise ValueError(f"unknown line.mode: {mode!r} (expected push | broadcast)")

    resp = requests.post(
        endpoint,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json=body,
        timeout=TIMEOUT,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"LINE API {resp.status_code}: {resp.text}")

    return {"status": "sent", "mode": mode, "messages": len(chunks), "chars": len(text)}


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--test", action="store_true", help="push a hello-world test message")
    args = p.parse_args()
    if args.test:
        print(send("✅ [news-agent] LINE Messaging API 測試成功，每日快訊通道已就緒。"))
