"""python -m reach_video.iam migrate | bootstrap-owner --email X（密碼以互動方式輸入，不經參數或環境變數）。"""
from __future__ import annotations

import argparse
import getpass
import sys

from . import db, service


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="reach_video.iam")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate")
    b = sub.add_parser("bootstrap-owner")
    b.add_argument("--email", required=True)
    b.add_argument("--name", default="")
    u = sub.add_parser("unlock", help="解除帳號鎖定；加 --reset-password 一併重設密碼（救援用，僅主機存取）")
    u.add_argument("--email", required=True)
    u.add_argument("--reset-password", action="store_true")
    args = p.parse_args(argv)
    try:
        if args.cmd == "migrate":
            print("applied:", db.migrate() or "(none)")
            return 0
        if args.cmd == "unlock":
            pw = getpass.getpass("新密碼：") if args.reset_password else ""
            print("unlocked:", service.unlock_account(args.email, pw)["email"])
            return 0
        pw = getpass.getpass("密碼（至少 12 字元）：")
        if pw != getpass.getpass("再輸入一次："):
            print("兩次密碼不一致", file=sys.stderr)
            return 2
        print("owner created:", service.bootstrap_owner(args.email, pw, args.name)["email"])
        return 0
    except (service.IamError, db.DbNotConfigured) as exc:
        print(getattr(exc, "message", str(exc)), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
