"""M3-r1 G：寄信（SMTP；MAIL_ENABLED 預設關閉）。

契約（對話裁定）：
- send() 永不 raise：回 "sent"／"disabled"／"failed"。
- MAIL_ENABLED 非 true，或 SMTP_HOST／SMTP_USER／SMTP_PASSWORD 缺一 → "disabled"（不連線）。
- STARTTLS（ssl.create_default_context()）→ login（密碼去頭尾空白）→ send_message；
  純文字 UTF-8（email.message.EmailMessage）。
- 收件人需為合法 email；subject 去 CR/LF（標頭注入）。
- audit_logs 寫 mail.sent／mail.failed，detail 只含 purpose／note／錯誤類別
  （不得含密碼／token／完整連結）。
- CLI 冒煙：python -m reach_video.mailer --test <收件人>（僅 MAIL_ENABLED=true 真寄）。
"""
from __future__ import annotations

import re
import smtplib
import ssl
import sys
from email.message import EmailMessage

from .config import env

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def enabled() -> bool:
    return env("MAIL_ENABLED", "false").strip().lower() in ("1", "true", "yes", "on")


def base_url() -> str:
    return env("PUBLIC_BASE_URL").strip().rstrip("/")


def _smtp_conf() -> dict | None:
    host = env("SMTP_HOST")
    user = env("SMTP_USER")
    password = env("SMTP_PASSWORD").strip()  # 密碼去空白
    if not host or not user or not password:
        return None
    try:
        port = int(env("SMTP_PORT", "587") or 587)
    except ValueError:
        return None
    return {"host": host, "port": port, "user": user, "password": password}


def _audit(result: str, to: str, purpose: str, note: str = "", err_cls: str = "") -> None:
    """mail.sent／mail.failed 稽核（detail 不含密碼／token／連結）。"""
    from reach_video.iam import db, service
    detail: dict = {"purpose": purpose}
    if note:
        detail["note"] = note
    if err_cls:
        detail["error"] = err_cls
    try:
        with db.tx() as cur:
            service.audit(cur, f"mail.{result}", None, to, "", detail)
    except Exception as exc:  # audit 是輔助；不得影響郵件結果回報
        print(f"mailer: audit 寫入失敗（{type(exc).__name__}）", file=sys.stderr)


def send(to: str, subject: str, text: str, purpose: str = "", note: str = "") -> str:
    to = str(to or "").strip()
    if not _EMAIL_RE.fullmatch(to):
        _audit("failed", to, purpose, note, "invalid_recipient")
        return "failed"
    subject = " ".join(str(subject or "").split())  # 去 CR/LF（標頭注入）
    conf = _smtp_conf() if enabled() else None
    if conf is None:
        return "disabled"
    msg = EmailMessage()
    msg["From"] = env("MAIL_FROM") or conf["user"]
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(str(text or ""), charset="utf-8")
    try:
        with smtplib.SMTP(conf["host"], conf["port"], timeout=10) as s:
            s.starttls(context=ssl.create_default_context())
            s.login(conf["user"], conf["password"])
            s.send_message(msg)
    except Exception as exc:
        _audit("failed", to, purpose, note, type(exc).__name__)
        return "failed"
    _audit("sent", to, purpose, note)
    return "sent"


def send_many(tos, subject: str, text: str, purpose: str = "") -> str:
    """多收件人（去重）；彙總：任一 failed → failed，任一 sent → sent，否則 disabled。"""
    results = [send(t, subject, text, purpose=purpose) for t in dict.fromkeys(tos)]
    if "failed" in results:
        return "failed"
    if "sent" in results:
        return "sent"
    return "disabled"


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(prog="python -m reach_video.mailer",
                                description="REACH 寄信工具（僅 MAIL_ENABLED=true 時真的寄信）")
    p.add_argument("--test", metavar="收件人", help="寄一封測試信；只輸出 sent/failed/disabled，不印憑證")
    args = p.parse_args()
    if not args.test:
        p.print_help()
        sys.exit(2)
    r = send(args.test, "REACH 寄信測試",
             "這是 REACH 的寄信測試（python -m reach_video.mailer --test）。收到即代表 SMTP 設定正確。",
             purpose="selftest")
    print(r)
    sys.exit(0 if r == "sent" else 1)
