"""Gmail SMTP sender.

Uses smtp.gmail.com:587 with STARTTLS and an App Password (2FA required on the
Gmail account). Reads credentials from env vars GMAIL_USER / GMAIL_APP_PASSWORD,
and recipient configuration from config/recipients.yaml.
"""

from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path

import yaml

CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "recipients.yaml"
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587


def _load_recipients() -> dict:
    with CONFIG_PATH.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def send(subject: str, html_body: str) -> dict:
    """Send HTML newsletter via Gmail SMTP. Returns delivery summary."""
    user = os.environ["GMAIL_USER"]
    password = os.environ["GMAIL_APP_PASSWORD"]
    cfg = _load_recipients()

    to_list: list[str] = cfg.get("to") or []
    cc_list: list[str] = cfg.get("cc") or []
    bcc_list: list[str] = cfg.get("bcc") or []
    if not to_list:
        raise ValueError("recipients.yaml has empty 'to' list")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((cfg.get("sender", "AI 趨勢週報"), user))
    msg["To"] = ", ".join(to_list)
    if cc_list:
        msg["Cc"] = ", ".join(cc_list)
    msg.set_content("此封信件為 HTML 格式，請使用支援 HTML 的郵件用戶端閱讀。")
    msg.add_alternative(html_body, subtype="html")

    all_recipients = to_list + cc_list + bcc_list
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as smtp:
        smtp.starttls()
        smtp.login(user, password)
        smtp.send_message(msg, from_addr=user, to_addrs=all_recipients)

    return {
        "status": "sent",
        "to": to_list,
        "cc": cc_list,
        "bcc_count": len(bcc_list),
        "subject": subject,
    }


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--test", action="store_true", help="send a hello-world test email")
    args = p.parse_args()
    if args.test:
        result = send(
            subject="[news-agent] SMTP self-test",
            html_body="<p>If you see this, Gmail SMTP is wired up correctly.</p>",
        )
        print(result)
