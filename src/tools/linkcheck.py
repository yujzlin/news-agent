"""Pre-publish link validation.

Every URL that will appear in the LINE message is fetched for real before
sending: HEAD first (cheap), falling back to GET when a site rejects HEAD.
Redirects are followed and the final resolved URL is returned so the message
carries the canonical link instead of a redirector.

Verdicts distinguish two very different failures:
  ok          server served the page (2xx/3xx) — safe to publish
  bot_blocked 401/403/405/429 — the server answered, so the URL is real and a
              human tapping it in LINE will get the page; only automated
              clients are refused. Publishable. Several sources in
              config/sources.yaml (Reuters, Bloomberg) behave this way, so
              treating these as broken would silently empty whole categories.
  broken      404/410/5xx or a connection/DNS/timeout error — do not publish
"""

from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import requests

TIMEOUT = 10  # seconds per request
HEADERS = {
    # Some news sites 403 obvious bots; present a plain browser UA.
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
}


# Servers answered but refused an automated client; a real browser still works.
BOT_BLOCK_STATUSES = {401, 403, 405, 429}


def _verdict(status: int) -> str:
    if status < 400:
        return "ok"
    if status in BOT_BLOCK_STATUSES:
        return "bot_blocked"
    return "broken"


def _check_one(url: str) -> dict[str, Any]:
    try:
        resp = requests.head(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
        # HEAD is often unsupported or blanket-refused; confirm with a real GET
        # before calling the link bad.
        if resp.status_code >= 400:
            resp = requests.get(
                url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True, stream=True
            )
            resp.close()
        verdict = _verdict(resp.status_code)
        return {
            "url": url,
            "verdict": verdict,
            "publishable": verdict in ("ok", "bot_blocked"),
            "status": resp.status_code,
            "final_url": resp.url,
            # On a bot block the redirect may have landed on a challenge page,
            # so keep the original link; otherwise prefer the resolved one.
            "publish_url": resp.url if verdict == "ok" else url,
        }
    except requests.RequestException as exc:
        return {
            "url": url,
            "verdict": "broken",
            "publishable": False,
            "status": None,
            "final_url": None,
            "publish_url": None,
            "error": str(exc),
        }


def validate(urls: list[str]) -> list[dict[str, Any]]:
    """Check each URL; preserves input order."""
    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(_check_one, urls))


if __name__ == "__main__":
    import json

    args = sys.argv[1:]
    if not args:
        print("usage: python -m src.tools.linkcheck <url> [<url> ...]", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(validate(args), indent=2, ensure_ascii=False))
