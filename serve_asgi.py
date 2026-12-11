"""M2-8/M2-10：方案 A 執行環境——單一 ASGI 程序。

- `/mcp`：官方 mcp SDK v2 Streamable HTTP（stateless；同端點兼容 2025-11-25）；
  外層包 McpAuthMiddleware（Origin 白名單＋Bearer→reach:mcp）
- `/.well-known/oauth-protected-resource`：RFC 9728 metadata（OAuth AS 於 M2c）
- `/`：a2wsgi.WSGIMiddleware 包既有 Flask app（waitress 啟動方式 `python app.py` 不變）

用法：`python serve_asgi.py`（uvicorn，1 worker；REACH_PORT）。
"""
from __future__ import annotations

import os

import a2wsgi
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from reach_mcp.server import McpAuthMiddleware, build_server
from reach_video import config
from reach_video.services import flags
from reach_video.workspace import KNOWN_SCOPES

PROTOCOL_VERSION = "2026-07-28"


def _mcp_disabled(request: Request) -> JSONResponse:
    """M2C-12 P2：MCP_REMOTE=off 時 /mcp 與 metadata 的固定 404（不洩漏端點存在）。"""
    return JSONResponse({"error": "not_found"}, status_code=404)


def _protected_resource_metadata(request: Request) -> JSONResponse:
    base = os.environ.get("REACH_BASE_URL",
                          f"http://127.0.0.1:{os.environ.get('REACH_PORT', '35350')}").rstrip("/")
    return JSONResponse({
        "resource": f"{base}/mcp",
        "authorization_servers": [base],  # M2C-11：指向本服務 issuer（AS）
        "protocol_version": PROTOCOL_VERSION,
        "scopes_supported": sorted(KNOWN_SCOPES),
        "bearer_methods_supported": ["header"],
        "resource_documentation": f"{base}/docs/architecture/MCP_TOOL_CONTRACT.md",
    })


def _flask_app():
    import app as appmod
    return appmod.app


def build_root() -> Starlette:
    routes: list = []
    mcp_on = flags.mcp_remote()  # M2C-12 P2：flag 讀取點唯一（此處）；關閉時 /mcp 與
    # /.well-known/oauth-protected-resource 一併不掛載（→ 404，不洩漏端點存在）
    lifespan = None
    if mcp_on:
        server = build_server()
        mcp_app = server.streamable_http_app(stateless_http=True, json_response=True)
        # 取 SDK 組好的 /mcp Route endpoint（低層 ASGI callable）→ 外包 auth middleware
        mcp_route = next(r for r in mcp_app.routes if getattr(r, "path", None) == "/mcp")
        routes = [
            Route("/.well-known/oauth-protected-resource", _protected_resource_metadata, methods=["GET"]),
            Route("/mcp", McpAuthMiddleware(mcp_route.endpoint), methods=["GET", "POST", "DELETE"]),
        ]
        lifespan = mcp_app.router.lifespan_context
    else:
        # 不落進 Flask 的 Mount（否則 POST /mcp 會吃 CSRF 403 而非 404）
        routes = [
            Route("/.well-known/oauth-protected-resource", _mcp_disabled, methods=["GET"]),
            Route("/mcp", _mcp_disabled, methods=["GET", "POST", "DELETE"]),
        ]
    routes.append(Mount("/", app=a2wsgi.WSGIMiddleware(_flask_app())))
    return Starlette(routes=routes, lifespan=lifespan)


root = build_root()


def main() -> None:
    from app import reconcile_stuck_shots, recover_orphan_local_jobs, repair_video_writebacks  # STAB-01／P0 R-02

    recover_orphan_local_jobs()
    reconcile_stuck_shots()
    repair_video_writebacks()
    port = int(os.environ.get("REACH_PORT", "35350"))
    uvicorn.run(root, host=os.environ.get("REACH_HOST", "127.0.0.1"), port=port, workers=1)


if __name__ == "__main__":
    main()
