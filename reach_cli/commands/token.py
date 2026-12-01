"""reach token：PAT 管理（M2-6）。以帳密登入取得 session（cookie）後呼叫 self 政策端點。

憑證來源：REACH_EMAIL／REACH_PASSWORD 環境變數（不入 argv、不存設定檔、不輸出）。
PAT 明文只在 create 回應出現一次；輸出一律 JSON（main._emit）。
"""
from __future__ import annotations

import os

from ..client import CliError, EXIT_USAGE


def _login(client, _args) -> None:
    """帳密登入；Set-Cookie 由 Client.request 捕捉。先清掉 Bearer（token 管理端點
    不宣告 token_scopes，Bearer 會被 403；管理一律走 session）。"""
    email = os.environ.get("REACH_EMAIL", "")
    password = os.environ.get("REACH_PASSWORD", "")
    if not email or not password:
        raise CliError("缺少 REACH_EMAIL／REACH_PASSWORD 環境變數（token 管理需登入）", EXIT_USAGE)
    saved, client._token = client._token, ""
    try:
        client.post("/api/auth/login", {"email": email, "password": password})
    finally:
        client._token = saved


def create(client, args) -> dict:
    _login(client, args)
    body = {
        "name": args.name,
        "scopes": list(args.scope),
        "ttl_days": args.ttl_days,
    }
    if args.workspace:
        body["workspace_ids"] = list(args.workspace)
    return client.post("/api/auth/tokens", body)


def listing(client, args) -> dict:
    _login(client, args)
    return client.get("/api/auth/tokens")


def revoke(client, args) -> dict:
    _login(client, args)
    return client.request("DELETE", f"/api/auth/tokens/{args.token_id}")
