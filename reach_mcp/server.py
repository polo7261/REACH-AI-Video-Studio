"""MCP server 組裝（M2-9）＋ /mcp HTTP 層驗證（M2-10：Origin 白名單、Bearer→reach:mcp）。"""
from __future__ import annotations

import asyncio
import contextvars
import json
import os
from urllib.parse import urlsplit

from mcp.server.mcpserver import MCPServer

from reach_mcp import tools as t
from reach_mcp.context import ToolCtx

_current_ctx: contextvars.ContextVar[ToolCtx | None] = contextvars.ContextVar("reach_mcp_ctx", default=None)


def _wrap(fn, side_effect: str = "none", tool_name: str = ""):
    """工具函式（首參 ToolCtx）→ SDK 簽名（首參 mcp Context，schema 自其餘參數生成）。
    執行時從 contextvar 取得 HTTP 層建立的 ToolCtx；每次呼叫寫 ToolCall＋audit_logs（§6）。"""
    import functools
    import inspect
    import time

    from mcp.server.mcpserver.context import Context

    sig = inspect.signature(fn)
    rest = list(sig.parameters.values())[1:]
    hints = {k: v for k, v in getattr(fn, "__annotations__", {}).items() if k != "ctx"}

    @functools.wraps(fn)
    def wrapper(**kw):
        kw.pop("ctx", None)  # SDK 以 kwarg 注入 Context；ToolCtx 走 contextvar
        from reach_mcp.audit import args_fingerprint, record_tool_call

        ctx = _ctx()
        args_sha, args_size = args_fingerprint({k: v for k, v in kw.items()})
        start = time.time()
        try:
            out = fn(ctx, **kw)
        except Exception as exc:
            code = getattr(exc, "code", "internal")
            record_tool_call(ctx.user.get("id"), wrapper.__name__, "director", kw, "failed",
                             error_code=code, side_effect=side_effect,
                             duration_ms=int((time.time() - start) * 1000))
            raise
        record_tool_call(ctx.user.get("id"), wrapper.__name__, "director", kw,
                         "failed" if getattr(out, "is_error", False) else "done",
                         error_code=(getattr(out, "structured_content", {}) or {}).get("error", {}).get("code"),
                         side_effect=side_effect,
                         duration_ms=int((time.time() - start) * 1000))
        return out

    wrapper.__name__ = tool_name or fn.__name__
    wrapper.__annotations__ = {"ctx": Context, **hints}
    wrapper.__signature__ = inspect.Signature(
        [inspect.Parameter("ctx", inspect.Parameter.POSITIONAL_ONLY, annotation=Context)] + rest,
        return_annotation=sig.return_annotation)
    return wrapper

DEFAULT_ORIGINS = "http://127.0.0.1:35350,http://localhost:35350"


def _origin_allowed(origin: str) -> bool:
    allowed = [o.strip() for o in os.environ.get("REACH_MCP_ORIGINS", DEFAULT_ORIGINS).split(",") if o.strip()]
    return origin in allowed


def _metadata_url() -> str:
    base = os.environ.get("REACH_BASE_URL", f"http://127.0.0.1:{os.environ.get('REACH_PORT', '35350')}").rstrip("/")
    return f"{base}/.well-known/oauth-protected-resource"


def _flask_app():
    import app as appmod
    return appmod.app


async def _send_json(send, status: int, payload: dict, extra_headers: list | None = None) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    for k, v in (extra_headers or []):
        headers.append((k.lower().encode(), v.encode()))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


def _unauthenticated_headers() -> list[tuple[str, str]]:
    return [("WWW-Authenticate", f'Bearer resource_metadata="{_metadata_url()}"')]


class McpAuthMiddleware:
    """包住 SDK 的 /mcp endpoint：Origin 白名單＋Bearer（audience=reach:mcp）→ ToolCtx。"""

    def __init__(self, endpoint):
        self.endpoint = endpoint

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.endpoint(scope, receive, send)
        headers = {k.lower(): v for k, v in scope.get("headers", []) if isinstance(k, bytes)}
        origin = headers.get(b"origin", b"").decode()
        if origin and not _origin_allowed(origin):
            return await _send_json(send, 403, {"error": {"code": "forbidden_scope", "message": "Origin 未在白名單"}})
        auth = headers.get(b"authorization", b"").decode()
        if not auth.startswith("Bearer ") or not auth[7:].strip():
            return await _send_json(send, 401, {"error": "unauthenticated"}, _unauthenticated_headers())
        from reach_video.iam import tokens as iam_tokens
        from reach_video.iam import oauth as iam_oauth
        # M2C-10：PAT 與 OAuth 分開開關；兩者皆關才不查 resolve（fail-closed 401）
        if not iam_tokens.enabled() and not iam_oauth.oauth_enabled():
            return await _send_json(send, 401, {"error": "unauthenticated"}, _unauthenticated_headers())

        try:
            hit = await asyncio.to_thread(iam_tokens.resolve, auth[7:].strip(), iam_tokens.MCP_AUDIENCE)
        except Exception:  # DB 未設定／連線失敗：fail-closed 401
            hit = None
        if not hit:
            return await _send_json(send, 401, {"error": "unauthenticated"}, _unauthenticated_headers())
        # M2C-10：token kind 各自受開關節制（pat→PAT_ENABLED；oauth→OAUTH_ENABLED）
        kind = hit["token"].get("kind", "")
        if (kind == "pat" and not iam_tokens.enabled()) or \
                (kind == "oauth" and not iam_oauth.oauth_enabled()):
            return await _send_json(send, 401, {"error": "unauthenticated"}, _unauthenticated_headers())
        from reach_video.services import authz as svc_authz

        principal = svc_authz.Principal(
            user_id=hit["user"]["id"], token_id=str(hit["token"]["id"]),
            scopes=frozenset(hit["token"]["scopes"] or ()),
            workspace_allowlist=(frozenset(hit["token"]["workspace_ids"])
                                 if hit["token"]["workspace_ids"] else None))
        ctx = ToolCtx(_flask_app(), hit["user"], principal)
        tok = _current_ctx.set(ctx)
        try:
            return await self.endpoint(scope, receive, send)
        finally:
            _current_ctx.reset(tok)


def _ctx() -> ToolCtx:
    ctx = _current_ctx.get()
    if ctx is None:
        raise RuntimeError("mcp context missing")
    return ctx


def build_server() -> MCPServer:
    """組裝 MCPServer 並註冊 P0 工具（MCP_TOOL_CONTRACT.md §2）。"""
    server = MCPServer(name="REACH AI Video Studio", version="m2",
                       instructions="P0：Director 專案與前期製作。工具回 JSON；錯誤契約見 MCP_TOOL_CONTRACT.md §5。")

    reg = [
        ("director_create_project", t.t_director_create_project,
         "在指定 workspace 建 DirectorProject；回 project_id、url", "write"),
        ("director_list_projects", t.t_director_list_projects,
         "只列本人有權限的 DirectorProject（分頁）", "none"),
        ("director_get_project", t.t_director_get_project,
         "回專案摘要＋各實體 revision；不含全文來源", "none"),
        ("director_import_markdown", t.t_director_import_markdown,
         "單一 Markdown → SourceDocument（不自動推導劇本）", "write"),
        ("director_import_package", t.t_director_import_package,
         "匯入 Production Package（JSON package；zip 以 zip_base64 帶入）；dry_run=true 回 Preview", "write"),
        ("director_get_sources", t.t_director_get_sources,
         "列來源 metadata；include_content 需逐一指定", "none"),
        ("director_update_script", t.t_director_update_script,
         "全量更新劇本；需 expected_revision", "write"),
        ("director_update_shots", t.t_director_update_shots,
         "依 shot_id upsert／刪除；回受影響清單", "write"),
        ("director_set_characters", t.t_director_set_characters,
         "依 character_id upsert 角色", "write"),
        ("director_set_scenes", t.t_director_set_scenes,
         "依 scene_id upsert 場景", "write"),
        ("director_set_style", t.t_director_set_style,
         "更新 Visual Bible", "write"),
        ("director_attach_skill", t.t_director_attach_skill,
         "存 SkillReference（slug+version+sha256）", "write"),
        ("director_get_artifacts", t.t_director_get_artifacts,
         "列出專案 artifact 清單", "none"),
        ("skill_list", t.t_skill_list, "列出 Skill 庫", "none"),
        ("skill_read", t.t_skill_read, "讀取 Skill 內容與 sha256", "none"),
        ("model_list", t.t_model_list, "列出可用模型（不含金鑰）", "none"),
        ("model_capabilities", t.t_model_capabilities, "單一模型的能力", "none"),
    ]
    for name, fn, desc, side_effect in reg:
        # 工具自行組 CallToolResult（structured_content＝契約 payload），不另建 output model
        server.add_tool(_wrap(fn, side_effect, name), name=name, description=desc, structured_output=False)
    return server
