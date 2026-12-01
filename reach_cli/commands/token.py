"""reach token：PAT 管理（M2-6）。以帳密登入取得 session（cookie）後呼叫 self 政策端點。

憑證來源：REACH_EMAIL／REACH_PASSWORD 環境變數（不入 argv、不存設定檔、不輸出）。
PAT 明文只在 create 回應出現一次；輸出一律 JSON（main._emit）。
"""
from __future__ import annotations

import os

from ..client import CliError, EXIT_USAGE


def _management(client, fn):
    """r2 AUTH-08：整段管理操作（login＋後續請求）皆不帶 Bearer——token 管理端點
    不宣告 token_scopes，Bearer 優先會被 403。結束後恢復原值。"""
    email = os.environ.get("REACH_EMAIL", "")
    password = os.environ.get("REACH_PASSWORD", "")
    if not email or not password:
        raise CliError("缺少 REACH_EMAIL／REACH_PASSWORD 環境變數（token 管理需登入）", EXIT_USAGE)
    saved, client._token = client._token, ""
    try:
        client.post("/api/auth/login", {"email": email, "password": password})  # Set-Cookie 由 Client.request 捕捉
        return fn()
    finally:
        client._token = saved


def create(client, args) -> dict:
    def go():
        body = {
            "name": args.name,
            "scopes": list(args.scope),
            "ttl_days": args.ttl_days,
        }
        if getattr(args, "audience", None):
            body["audience"] = args.audience  # r2 AUTH-07：指定 audience（reach:mcp 供 MCP 用）
        if args.workspace:
            body["workspace_ids"] = list(args.workspace)
        return client.post("/api/auth/tokens", body)
    return _management(client, go)


def listing(client, args) -> dict:
    return _management(client, lambda: client.get("/api/auth/tokens"))


def revoke(client, args) -> dict:
    return _management(client, lambda: client.request("DELETE", f"/api/auth/tokens/{args.token_id}"))
