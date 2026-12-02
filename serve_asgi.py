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
from reach_video.workspace import KNOWN_SCOPES

PROTOCOL_VERSION = "2026-07-28"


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
    server = build_server()
    mcp_app = server.streamable_http_app(stateless_http=True, json_response=True)
    # 取 SDK 組好的 /mcp Route endpoint（低層 ASGI callable）→ 外包 auth middleware
    mcp_route = next(r for r in mcp_app.routes if getattr(r, "path", None) == "/mcp")
    routes = [
        Route("/.well-known/oauth-protected-resource", _protected_resource_metadata, methods=["GET"]),
        Route("/mcp", McpAuthMiddleware(mcp_route.endpoint), methods=["GET", "POST", "DELETE"]),
        Mount("/", app=a2wsgi.WSGIMiddleware(_flask_app())),
    ]
    return Starlette(routes=routes, lifespan=mcp_app.router.lifespan_context)


root = build_root()


def main() -> None:
    port = int(os.environ.get("REACH_PORT", "35350"))
    uvicorn.run(root, host=os.environ.get("REACH_HOST", "127.0.0.1"), port=port, workers=1)


if __name__ == "__main__":
    main()
