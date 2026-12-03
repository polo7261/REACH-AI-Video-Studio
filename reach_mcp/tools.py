"""P0 工具（MCP_TOOL_CONTRACT.md §2）。只呼叫 reach_video/services/*；邊界規則見 __init__。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable

from mcp.types import CallToolResult, TextContent

from reach_mcp.context import ToolCtx
from reach_mcp.errors import McpError
from reach_video.services import director as svc_director
from reach_video.services import idempotency as svc_idem
from reach_video.services import package as svc_package

_JSON_SAFE = lambda obj: json.loads(json.dumps(obj, ensure_ascii=False, default=str))


def _result(payload: dict) -> CallToolResult:
    text = json.dumps(_JSON_SAFE(payload), ensure_ascii=False)
    return CallToolResult(content=[TextContent(type="text", text=text)],
                          structured_content=_JSON_SAFE(payload))


def _error_result(code: str, message: str, *, status: int = 400,
                  retryable: bool = False, details: dict | None = None) -> CallToolResult:
    payload = {"error": {"code": code, "message": message, "retryable": retryable,
                         "details": details or {}}}
    text = json.dumps(_JSON_SAFE(payload), ensure_ascii=False)
    return CallToolResult(content=[TextContent(type="text", text=text)],
                          structured_content=_JSON_SAFE(payload), is_error=True)


def _err(exc: Exception) -> CallToolResult:
    """services 例外 → §5 錯誤契約（code/status 對應 app 的錯誤 handler）。"""
    from reach_video.iam.service import IamError
    from reach_video.services.director import DirectorError, RevisionConflict
    from reach_video.workspace import AuthzError

    if isinstance(exc, McpError):
        return _error_result(exc.code, exc.message, status=exc.status,
                             retryable=exc.retryable, details=exc.details)
    if isinstance(exc, AuthzError):  # ws.not_found()／ws.forbidden()（非成員／角色不足）
        code = "not_found" if exc.status == 404 else "forbidden_role"
        return _error_result(code, "找不到專案" if exc.status == 404 else "權限不足", status=exc.status)
    if isinstance(exc, RevisionConflict):
        return _error_result("conflict", exc.message, status=409,
                             details={"current_revision": exc.current_revision})
    if isinstance(exc, DirectorError):
        code = "not_found" if exc.status == 404 else ("validation_failed" if exc.status in (400, 422) else "internal")
        return _error_result(code, exc.message or exc.code, status=exc.status)
    if isinstance(exc, IamError):
        code = {401: "unauthenticated", 403: "forbidden_role", 404: "not_found"}.get(exc.status, "internal")
        return _error_result(code, exc.message, status=exc.status)
    return _error_result("internal", "內部錯誤", status=500)


def _cached_project_id(out: Any) -> str | None:
    """從冪等快取結果取目標專案 id（所有寫入型工具的結果都內嵌 project）。"""
    if not isinstance(out, dict):
        return None
    pid = out.get("project_id")
    if isinstance(pid, str) and pid:
        return pid
    project = out.get("project")
    if isinstance(project, dict) and isinstance(project.get("id"), str):
        return project["id"]
    return None


def _reauthorize_cached(ctx: ToolCtx, out: Any, side_effect: str) -> None:
    """r2 AUTH-03（§5.1）：冪等快取回傳前重驗目標的即時授權——成員資格／allowlist／
    角色可能已變。以專案現值為準：非成員 → 404；write 工具角色不足 → 403。"""
    pid = _cached_project_id(out)
    if not pid:
        return
    dp = ctx.run(svc_director.get_project, ctx.principal, pid)  # read 即時重驗（非成員 404）
    if side_effect == "write":
        from reach_video.services import authz as svc_authz

        wid = dp.get("workspace_id")
        if wid:
            ctx.run(svc_authz.authorize, ctx.principal, "write", wid)  # 角色即時重驗


def _with_idem(ctx: ToolCtx, operation: str, key: str | None,
               request_payload: dict, run: Callable[[], Any], side_effect: str) -> CallToolResult:
    """寫入型工具的 24h 冪等（§1 Idempotency）：無 key 直接跑；有 key 走 svc_idem 搶佔。"""
    if not key:
        return _result(ctx.run(run))
    principal_key = svc_package._principal_key(ctx.principal)
    blob = json.dumps(_JSON_SAFE(request_payload), ensure_ascii=False, sort_keys=True).encode()
    status, rec = svc_idem.claim(principal_key, operation, key, hashlib.sha256(blob).hexdigest(), {})
    if status == svc_idem.DONE:
        out = rec.get("result_ref") or {}
        _reauthorize_cached(ctx, out, side_effect)  # r2 AUTH-03：快取回傳前重驗即時授權
        return _result(out)
    if status == svc_idem.CONFLICT:
        return _error_result("conflict", "同 Idempotency-Key 但內容不同", status=409)
    if status == svc_idem.IN_PROGRESS:
        return _error_result("conflict", "相同鍵的呼叫仍在進行，請稍後重試", status=409, retryable=True)
    try:
        out = _JSON_SAFE(ctx.run(run))
        svc_idem.complete(principal_key, operation, key, out)
        return _result(out)
    except Exception:
        svc_idem.fail(principal_key, operation, key)
        raise


# ------------------------------------------------------------------ tools（註冊於 server.py）


def t_director_create_project(ctx: ToolCtx, title: str, workspace_id: str | None = None,
                              target: dict | None = None,
                              idempotency_key: str | None = None) -> CallToolResult:
    try:
        ctx.require_scope("director:write")
        payload = {"title": title, "workspace_id": workspace_id, "target": target}
        return _with_idem(ctx, "director_create_project", idempotency_key, payload,
                          lambda: _create_project(ctx, payload), side_effect="write")
    except Exception as exc:
        return _err(exc)


def _create_project(ctx: ToolCtx, payload: dict) -> dict:
    dp = svc_director.create_project(ctx.principal, title=payload["title"],
                                     workspace_id=payload.get("workspace_id"),
                                     target=payload.get("target"))
    return {"project_id": dp["id"], "workspace_id": dp.get("workspace_id"), "rev": dp.get("rev"),
            "url": f"/director/{dp['id']}", "project": dp}


def t_director_list_projects(ctx: ToolCtx, limit: int = 50, offset: int = 0) -> CallToolResult:
    try:
        ctx.require_scope("director:read")
        rows = ctx.run(svc_director.list_projects, ctx.principal)
        total = len(rows)
        page = rows[max(0, offset):max(0, offset) + max(1, min(limit, 200))]
        return _result({"projects": page, "total": total, "offset": offset,
                        "next_offset": (offset + len(page)) if offset + len(page) < total else None})
    except Exception as exc:
        return _err(exc)


def t_director_get_project(ctx: ToolCtx, project_id: str) -> CallToolResult:
    """摘要＋各實體 revision；不含全文來源（契約）。"""
    try:
        ctx.require_scope("director:read")
        dp = ctx.run(svc_director.get_project, ctx.principal, project_id)
        counts = {k: len(dp.get(k) or []) for k in svc_director.LIST_ENTITIES}
        singletons = {k: (bool(dp.get(k)) if isinstance(dp.get(k), (dict, list)) else dp.get(k))
                      for k in svc_director.SINGLETONS}
        return _result({"project_id": dp["id"], "title": dp.get("title"), "status": dp.get("status"),
                        "workspace_id": dp.get("workspace_id"), "rev": dp.get("rev"),
                        "created_by": dp.get("created_by"), "entity_counts": counts,
                        "singletons_present": singletons, "url": f"/director/{dp['id']}"})
    except Exception as exc:
        return _err(exc)


def t_director_import_markdown(ctx: ToolCtx, project_id: str, markdown: str, name: str = "",
                               expected_revision: int | None = None,
                               idempotency_key: str | None = None) -> CallToolResult:
    """單一 Markdown → SourceDocument（不自動推導劇本；M2）。"""
    try:
        ctx.require_scope("director:write")
        if not (markdown or "").strip():
            return _error_result("validation_failed", "markdown 必填", status=422)
        content_sha = hashlib.sha256(markdown.encode("utf-8")).hexdigest()
        payload = {"project_id": project_id, "markdown_sha256": content_sha}
        return _with_idem(ctx, "director_import_markdown", idempotency_key, payload,
                          lambda: _import_markdown(ctx, project_id, markdown, name,
                                                   content_sha, expected_revision),
                          side_effect="write")
    except Exception as exc:
        return _err(exc)


def _import_markdown(ctx: ToolCtx, project_id: str, markdown: str, name: str,
                     content_sha: str, expected_revision: int | None) -> dict:
    from reach_video.services.director import new_id

    sd = {"id": new_id("src"), "name": (name or "").strip() or "imported-markdown",
          "content": markdown, "content_sha256": content_sha, "media": []}
    dp = ctx.run(svc_director.upsert_entity, ctx.principal, project_id,
                 "source_documents", sd, expected_revision)
    return {"project_id": project_id, "source_id": sd["id"], "content_sha256": content_sha,
            "rev": dp.get("rev"), "project": dp}


def t_director_import_package(ctx: ToolCtx, package: dict, project_id: str | None = None,
                              expected_revision: int | None = None, dry_run: bool = False,
                              zip_base64: str | None = None) -> CallToolResult:
    try:
        ctx.require_scope("director:write")
        zip_bytes = None
        if zip_base64:
            import base64

            zip_bytes = base64.b64decode(zip_base64, validate=True)
        out = ctx.run(svc_package.import_package, ctx.principal, package,
                      project_id=(None if project_id in (None, "", "new") else project_id),
                      expected_revision=expected_revision, dry_run=dry_run,
                      zip_bytes=zip_bytes)
        return _result(out)
    except Exception as exc:
        return _err(exc)


def t_director_get_sources(ctx: ToolCtx, project_id: str, source_ids: list[str] | None = None,
                           include_content: bool = False) -> CallToolResult:
    try:
        ctx.require_scope("director:read")
        dp = ctx.run(svc_director.get_project, ctx.principal, project_id)
        rows = dp.get("source_documents") or []
        if source_ids:
            rows = [r for r in rows if r.get("id") in set(source_ids) or r.get("source_id") in set(source_ids)]
        out = []
        for r in rows:
            item = {k: r.get(k) for k in ("id", "source_id", "name", "content_sha256", "created_at",
                                          "origin", "kind", "media") if k in r}
            if include_content:
                item["content"] = r.get("content")
            out.append(item)
        return _result({"sources": out})
    except Exception as exc:
        return _err(exc)


def _upsert(ctx: ToolCtx, project_id: str, entity_type: str, entity: dict,
            expected_revision: int | None) -> dict:
    dp = ctx.run(svc_director.upsert_entity, ctx.principal, project_id, entity_type,
                 entity, expected_revision)
    id_field = svc_director.LIST_ENTITIES[entity_type][1]
    return {"project_id": project_id, "entity_id": entity.get(id_field),
            "rev": dp.get("rev"), "project": dp}


def t_director_update_script(ctx: ToolCtx, project_id: str, script: dict,
                             expected_revision: int, idempotency_key: str | None = None) -> CallToolResult:
    try:
        ctx.require_scope("director:write")
        return _with_idem(ctx, "director_update_script", idempotency_key,
                          {"project_id": project_id, "script": script},
                          lambda: _result_payload(ctx, _update_script(ctx, project_id, script, expected_revision)),
                          side_effect="write")
    except Exception as exc:
        return _err(exc)


def _update_script(ctx: ToolCtx, project_id: str, script: dict, expected_revision: int) -> dict:
    dp = ctx.run(svc_director.update_project, ctx.principal, project_id, {"script": script},
                 expected_revision)
    return {"project_id": project_id, "rev": dp.get("rev"), "project": dp}


def _result_payload(ctx: ToolCtx, out: dict) -> dict:
    return out


def t_director_update_shots(ctx: ToolCtx, project_id: str, upserts: list[dict] | None = None,
                            delete_ids: list[str] | None = None, expected_revision: int | None = None,
                            idempotency_key: str | None = None) -> CallToolResult:
    try:
        ctx.require_scope("director:write")
        payload = {"project_id": project_id,
                   "upserts_sha256": hashlib.sha256(json.dumps(upserts or [], sort_keys=True, default=str).encode()).hexdigest(),
                   "delete_ids": sorted(delete_ids or [])}
        return _with_idem(ctx, "director_update_shots", idempotency_key, payload,
                          lambda: _update_shots(ctx, project_id, upserts or [], delete_ids or [],
                                                expected_revision),
                          side_effect="write")
    except Exception as exc:
        return _err(exc)


def _update_shots(ctx: ToolCtx, project_id: str, upserts: list[dict], delete_ids: list[str],
                  expected_revision: int | None) -> dict:
    updated: list[str] = []
    dp = None
    for e in upserts:
        dp = ctx.run(svc_director.upsert_entity, ctx.principal, project_id, "shots", e,
                     expected_revision if not updated else None)
        updated.append(e.get("shot_id") or "")
    deleted: list[str] = []
    for sid in delete_ids:
        dp = ctx.run(svc_director.delete_entity, ctx.principal, project_id, "shots", sid,
                     expected_revision if not updated and not deleted else None)
        deleted.append(sid)
    return {"project_id": project_id, "updated_shot_ids": updated, "deleted_shot_ids": deleted,
            "affected_canvas_nodes": [], "rev": (dp or {}).get("rev"),
            "conflicts": []}


def _set_entity(entity_type: str):
    def _tool(ctx: ToolCtx, project_id: str, entity: dict, expected_revision: int | None = None,
              idempotency_key: str | None = None) -> CallToolResult:
        try:
            ctx.require_scope("director:write")
            id_field = svc_director.LIST_ENTITIES[entity_type][1]
            payload = {"project_id": project_id, "entity_id": entity.get(id_field), "entity_type": entity_type}
            return _with_idem(ctx, f"director_set_{entity_type}", idempotency_key, payload,
                              lambda: _result_payload(ctx, _upsert(ctx, project_id, entity_type, entity, expected_revision)),
                              side_effect="write")
        except Exception as exc:
            return _err(exc)
    return _tool


t_director_set_characters = _set_entity("characters")
t_director_set_scenes = _set_entity("scenes")


def t_director_set_style(ctx: ToolCtx, project_id: str, visual_bible: dict,
                         expected_revision: int, idempotency_key: str | None = None) -> CallToolResult:
    """Visual Bible（singleton 區塊；走 update_project，需 expected_revision）。"""
    try:
        ctx.require_scope("director:write")
        return _with_idem(ctx, "director_set_style", idempotency_key,
                          {"project_id": project_id, "visual_bible_sha256": hashlib.sha256(
                              json.dumps(visual_bible, sort_keys=True, default=str).encode()).hexdigest()},
                          lambda: _result_payload(ctx, _update_style(ctx, project_id, visual_bible, expected_revision)),
                          side_effect="write")
    except Exception as exc:
        return _err(exc)


def _update_style(ctx: ToolCtx, project_id: str, visual_bible: dict, expected_revision: int) -> dict:
    dp = ctx.run(svc_director.update_project, ctx.principal, project_id,
                 {"visual_bible": visual_bible}, expected_revision)
    return {"project_id": project_id, "rev": dp.get("rev"), "project": dp}


def t_director_attach_skill(ctx: ToolCtx, project_id: str, slug: str, version: str,
                            sha256_hex: str, expected_revision: int | None = None,
                            idempotency_key: str | None = None) -> CallToolResult:
    try:
        ctx.require_scope("director:write")
        payload = {"project_id": project_id, "slug": slug, "version": version, "sha256": sha256_hex}
        return _with_idem(ctx, "director_attach_skill", idempotency_key, payload,
                          lambda: _result_payload(
                              ctx,
                              _upsert(ctx, project_id, "skill_references",
                                      {"id": svc_director.new_id("skr"), "slug": slug,
                                       "version": version, "sha256": sha256_hex},
                                      expected_revision)),
                          side_effect="write")
    except Exception as exc:
        return _err(exc)


def t_director_get_artifacts(ctx: ToolCtx, project_id: str) -> CallToolResult:
    try:
        ctx.require_scope("director:read")
        dp = ctx.run(svc_director.get_project, ctx.principal, project_id)
        arts = dp.get("artifacts") or []
        return _result({"artifacts": arts, "project_id": project_id})
    except Exception as exc:
        return _err(exc)


# ---- skill / model（唯讀；skill 沿用 /api/skills 資料；model 來自 config.PROVIDERS，不含金鑰）----

_SKILL_ROOT = Path(__file__).resolve().parent.parent / "skill"
_SKILL_LANG_FILES = {"tc": "SKILL.md", "sc": "SKILL.zh-Hans.md", "en": "SKILL.en.md"}


def _skill_dirs() -> dict[str, dict]:
    out: dict[str, dict] = {}
    if not _SKILL_ROOT.is_dir():
        return out
    for cat in sorted(_SKILL_ROOT.iterdir()):
        if not cat.is_dir():
            continue
        for d in sorted(cat.iterdir()):
            meta = d / "meta.json"
            if d.is_dir() and meta.is_file():
                try:
                    m = json.loads(meta.read_text(encoding="utf-8"))
                except (ValueError, OSError):
                    m = {}
                out[d.name] = {"meta": m, "dir": d, "category": cat.name}
    return out


def t_skill_list(ctx: ToolCtx) -> CallToolResult:
    from reach_video.services import skill_access  # SKL-02

    try:
        ctx.require_scope("skill:read")
        rows = []
        for slug, info in _skill_dirs().items():
            m = info["meta"] or {}
            rows.append({"slug": slug, "category": info["category"],
                         "name": m.get("name", slug), "summary": m.get("summary", ""),
                         "restricted": not skill_access.can_view(ctx.user, m)})  # SKL-02
        return _result({"skills": rows})
    except Exception as exc:
        return _err(exc)


def t_skill_read(ctx: ToolCtx, slug: str, lang: str = "tc") -> CallToolResult:
    import re

    try:
        ctx.require_scope("skill:read")
        info = _skill_dirs().get(slug)
        if not re.fullmatch(r"[a-z0-9\-]+", slug or "") or info is None:
            raise McpError("not_found", f"未知 skill：{slug}", status=404)
        from reach_video.services import skill_access  # SKL-02

        if not skill_access.can_view(ctx.user, info["meta"]):
            raise McpError("forbidden", skill_access.RESTRICTED_MESSAGE, status=403)
        path = info["dir"] / _SKILL_LANG_FILES.get(lang, "SKILL.md")
        if not path.is_file():
            path = info["dir"] / "SKILL.md"
        text = path.read_text(encoding="utf-8")
        m = re.match(r"^---\n(.*?)\n---\n\n", text, re.S)
        content = text[m.end():] if m else text
        return _result({"slug": slug, "lang": lang, "frontmatter": m.group(1) if m else "",
                        "content": content,
                        "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()})
    except Exception as exc:
        return _err(exc)


def t_model_list(ctx: ToolCtx) -> CallToolResult:
    try:
        ctx.require_scope("model:read")
        from reach_video import config

        rows = ctx.run(lambda: [{"id": p["id"], "name": p["name"], "kind": p["kind"],
                                 "scope": p.get("scope", "cloud"),
                                 "key_state": "configured" if config.key_for(p["id"]) else "missing"}
                                for p in config.PROVIDERS.values()])
        return _result({"models": rows})
    except Exception as exc:
        return _err(exc)


def t_model_capabilities(ctx: ToolCtx, model_id: str) -> CallToolResult:
    try:
        ctx.require_scope("model:read")
        from reach_video import config

        def _cap():
            p = config.PROVIDERS.get(model_id)
            if p is None:
                return None
            return {"id": model_id, "name": p["name"], "kind": p["kind"], "scope": p.get("scope", "cloud"),
                    "capabilities": p.get("capabilities", {}), "extra": p.get("extra", {})}

        out = ctx.run(_cap)
        if out is None:
            raise McpError("not_found", f"未知 model：{model_id}", status=404)
        return _result(out)
    except Exception as exc:
        return _err(exc)
