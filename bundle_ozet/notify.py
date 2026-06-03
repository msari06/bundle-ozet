from __future__ import annotations

import logging
import shutil
import smtplib
import subprocess
import threading
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import TYPE_CHECKING

import httpx

if TYPE_CHECKING:
    from bundle_ozet.config import ChannelsConfig, NotifyConfig
    from bundle_ozet.models import AnalysisResult, NewsItem

log = logging.getLogger("bundle_ozet.notify")


def format_notification_body(
    item: "NewsItem",
    analysis: "AnalysisResult",
    detail_url: str | None = None,
) -> str:
    lines = [
        analysis.opportunity_thesis[:400],
    ]
    if analysis.categories:
        lines.append("")
        lines.append("Kategoriler: " + ", ".join(analysis.categories[:8]))
    lines.extend(
        [
            "",
            "Dikkat:",
        ]
    )
    for w in analysis.watch_out[:5]:
        lines.append(f"• {w}")
    if analysis.next_actions:
        lines.append("")
        lines.append("Sonraki adım:")
        for a in analysis.next_actions[:3]:
            lines.append(f"• {a}")
    if detail_url:
        lines.append("")
        lines.append(f"Detay (pano): {detail_url}")
    lines.append("")
    lines.append(item.link[:500])
    text = "\n".join(lines)
    return text[: 4000]


def is_quiet_hours(notify_cfg: "NotifyConfig", now: datetime | None = None) -> bool:
    start = notify_cfg.quiet_hours_start
    end = notify_cfg.quiet_hours_end
    if not start or not end:
        return False
    now = now or datetime.now()

    def to_minutes(s: str) -> int:
        parts = s.strip().split(":")
        h, m = int(parts[0]), int(parts[1]) if len(parts) > 1 else 0
        return h * 60 + m

    cur = now.hour * 60 + now.minute
    a, b = to_minutes(start), to_minutes(end)
    if a <= b:
        return a <= cur < b
    return cur >= a or cur < b


def notify_desktop(
    title: str,
    body: str,
    desktop_entry: str = "Bundle Özet",
    notify_cfg: "NotifyConfig | None" = None,
) -> None:
    exe = shutil.which("notify-send")
    if not exe:
        raise RuntimeError("notify-send bulunamadı; notify-send paketini kurun.")
    cmd: list[str] = [exe, "-a", desktop_entry, "-u", "normal"]
    if notify_cfg:
        if notify_cfg.hint_transient:
            cmd.extend(["-h", "int:transient:1"])
        if notify_cfg.try_action_button:
            cmd.extend(
                [
                    "--action",
                    "default=Pano",
                ]
            )
    cmd.extend([title[:120], body])
    r = subprocess.run(cmd, check=False, timeout=30, capture_output=True, text=True)
    if r.returncode != 0 and notify_cfg and notify_cfg.try_action_button:
        subprocess.run(
            [exe, "-a", desktop_entry, "-u", "normal", title[:120], body],
            check=False,
            timeout=30,
        )


def send_secondary_channels(
    ch: "ChannelsConfig",
    title: str,
    body: str,
    priority_score: int,
    desktop_min_priority: int,
) -> None:
    text = f"{title}\n\n{body}"[:8000]
    slack_min = (
        ch.slack_min_priority
        if ch.slack_min_priority is not None
        else desktop_min_priority
    )
    if ch.slack_webhook_url and priority_score >= slack_min:
        try:
            httpx.post(
                ch.slack_webhook_url,
                json={"text": f"*{title}*\n{body[:3500]}"},
                timeout=20.0,
            )
        except Exception:
            log.exception("Slack webhook hatası")
    tg_min = (
        ch.telegram_min_priority
        if ch.telegram_min_priority is not None
        else desktop_min_priority
    )
    if (
        ch.telegram_bot_token
        and ch.telegram_chat_id
        and priority_score >= tg_min
    ):
        try:
            httpx.post(
                f"https://api.telegram.org/bot{ch.telegram_bot_token}/sendMessage",
                data={
                    "chat_id": ch.telegram_chat_id,
                    "text": text[:4090],
                },
                timeout=20.0,
            )
        except Exception:
            log.exception("Telegram hatası")
    mail_min = (
        ch.email_min_priority
        if ch.email_min_priority is not None
        else desktop_min_priority
    )
    if ch.email_enabled and ch.smtp_to and ch.smtp_from and priority_score >= mail_min:
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = f"{ch.email_subject_prefix}{title[:120]}"
            msg["From"] = ch.smtp_from
            msg["To"] = ", ".join(ch.smtp_to)
            msg.attach(MIMEText(text, "plain", "utf-8"))
            with smtplib.SMTP(ch.smtp_host, ch.smtp_port, timeout=25) as smtp:
                if ch.smtp_use_tls:
                    smtp.starttls()
                if ch.smtp_user:
                    smtp.login(ch.smtp_user, ch.smtp_password)
                smtp.sendmail(ch.smtp_from, ch.smtp_to, msg.as_string())
        except Exception:
            log.exception("SMTP e-posta hatası")


def show_popup_window(title: str, body: str) -> None:
    import tkinter as tk
    from tkinter import scrolledtext

    root = tk.Tk()
    root.title(title[:80])
    root.attributes("-topmost", True)
    root.geometry("520x360")
    t = scrolledtext.ScrolledText(root, wrap=tk.WORD, font=("Sans", 10))
    t.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
    t.insert(tk.END, body)
    t.configure(state=tk.DISABLED)

    def close() -> None:
        root.destroy()

    b = tk.Button(root, text="Kapat", command=close)
    b.pack(pady=6)
    root.mainloop()


def notify_popup_async(title: str, body: str) -> None:
    th = threading.Thread(target=show_popup_window, args=(title, body), daemon=True)
    th.start()
