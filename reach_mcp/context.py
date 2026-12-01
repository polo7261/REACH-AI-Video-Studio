"""MCP 工具執行脈絡：flask app_context＋g.user＋scope 檢查（MCP_SERVER.md 方案 A）。"""
from __future__ import annotations

from typing import Any, Callable

from reach_mcp.audit import audit_denied
from reach_mcp.errors import McpError


class ToolCtx:
    """單次工具呼叫的上下文（由 HTTP 層以 token resolve 結果建立）。"""

    def __init__(self, flask_app, user: dict, principal):
        self.flask_app = flask_app
        self.user = user
        self.principal = principal

    def require_scope(self, scope: str) -> None:
        scopes = getattr(self.principal, "scopes", None)
        if not scopes or scope not in scopes:
            audit_denied(self.user.get("id"), "", scope)
            raise McpError("forbidden_scope", f"需要 scope：{scope}", status=403)

    def run(self, fn: Callable[..., Any], *args, **kwargs) -> Any:
        """在 flask app_context 內執行 services 呼叫（g.user／g.principal 設定，
        讓 workspace.authorize／_ws_reverify 原樣運作）。"""
        with self.flask_app.app_context():
            from flask import g
            g.user = self.user
            g.principal = self.principal
            return fn(*args, **kwargs)
