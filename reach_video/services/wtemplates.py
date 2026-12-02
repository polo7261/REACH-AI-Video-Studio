"""Workspace 範本（M3-2c）：角色／Visual Bible 存 workspace 層級、跨專案重用。

- 儲存：PG `workspace_templates`（migration 007）；同一 workspace (kind, name) 唯一，
  同名 save 即更新（冪等）。
- 授權：讀需 workspace read；寫／刪需 write（authz.authorize 統一入口）。
- apply：character → upsert_entity（id 由 payload 帶來或新簽）、visual_bible → singleton 更新；
  provenance origin=template、template_id=<id>。
"""
from __future__ import annotations

from typing import Optional

import json

from reach_video.iam import db
from reach_video.services import authz
from reach_video.services.director import (
    DirectorError,
    _now,
    new_id,
    update_project,
    upsert_entity,
)


class TemplateError(DirectorError):
    pass


_KINDS = ("character", "visual_bible")


def _check_kind(kind: str) -> None:
    if kind not in _KINDS:
        raise TemplateError(422, "unknown_template_kind", f"未知範本型別 {kind}")


def save(principal: authz.Principal, workspace_id: str, kind: str, name: str,
         payload: dict) -> dict:
    _check_kind(kind)
    authz.authorize(principal, "write", workspace_id)
    if not isinstance(payload, dict) or not payload:
        raise TemplateError(422, "invalid_template_payload", "payload 須為非空物件")
    name = str(name or "").strip()
    if not name:
        raise TemplateError(422, "invalid_template_name", "範本名稱不得為空")
    now = _now()
    with db.tx() as cur:
        cur.execute(
            "INSERT INTO workspace_templates (workspace_id, kind, name, payload, created_by)"
            " VALUES (%s, %s, %s, %s, %s)"
            " ON CONFLICT (workspace_id, kind, name) DO UPDATE SET"
            " payload = EXCLUDED.payload, created_by = EXCLUDED.created_by, updated_at = now()"
            " RETURNING id, workspace_id, kind, name, payload, created_by, created_at, updated_at",
            (workspace_id, kind, name, json.dumps(payload, ensure_ascii=False), principal.user_id),
        )
        return cur.fetchone()


def list(principal: authz.Principal, workspace_id: str,
         kind: Optional[str] = None) -> list[dict]:
    if kind is not None:
        _check_kind(kind)
    authz.authorize(principal, "read", workspace_id)
    with db.tx() as cur:
        if kind is None:
            cur.execute("SELECT * FROM workspace_templates WHERE workspace_id = %s"
                        " ORDER BY kind, name", (workspace_id,))
        else:
            cur.execute("SELECT * FROM workspace_templates WHERE workspace_id = %s AND kind = %s"
                        " ORDER BY name", (workspace_id, kind))
        return cur.fetchall()


def get(principal: authz.Principal, template_id: int) -> dict:
    with db.tx() as cur:
        cur.execute("SELECT * FROM workspace_templates WHERE id = %s", (template_id,))
        row = cur.fetchone()
    if row is None:
        raise TemplateError(404, "not_found", f"範本 {template_id} 不存在")
    authz.authorize(principal, "read", row["workspace_id"])
    return row


def delete(principal: authz.Principal, template_id: int) -> None:
    row = get(principal, template_id)  # 404／讀權限先驗
    authz.authorize(principal, "write", row["workspace_id"])
    with db.tx() as cur:
        cur.execute("DELETE FROM workspace_templates WHERE id = %s", (template_id,))


def apply(principal: authz.Principal, dp_id: str, template_id: int,
          mode: Optional[str] = None, expected_revision: Optional[int] = None) -> dict:
    row = get(principal, template_id)
    payload = dict(row["payload"] or {})
    if row["kind"] == "character":
        # M3-r1 M3-08：更新路徑（mode=update）需 expected_revision，缺 → 422；
        # 新增路徑（預設）移除來源 character_id／revision，產生新 id——
        # 同範本連續套用兩次 → 各新增一個角色（不互相覆寫）。
        if mode == "update":
            if not payload.get("character_id"):
                raise TemplateError(422, "invalid_template_payload", "此範本未含 character_id，無法更新既有角色")
            if expected_revision is None:
                raise TemplateError(422, "missing_expected_revision", "以範本更新既有角色需帶 expected_revision")
            payload["provenance"] = {"origin": "template", "template_id": row["id"],
                                     "kind": (payload.get("provenance") or {}).get("kind", "creative")}
            entity = upsert_entity(principal, dp_id, "characters", payload,
                                   expected_revision=int(expected_revision))
            return {"character_id": entity["character_id"], "revision": entity["revision"],
                    "mode": "update"}
        payload = {k: v for k, v in payload.items() if k not in ("character_id", "revision")}
        payload.setdefault("provenance", {})
        payload["provenance"]["origin"] = "template"
        payload["provenance"]["template_id"] = row["id"]
        payload["provenance"].setdefault("kind", "creative")
        entity = upsert_entity(principal, dp_id, "characters", payload)
        return {"character_id": entity["character_id"], "revision": entity["revision"],
                "mode": "create"}
    # visual_bible：singleton 更新（update_project 需 expected_revision；先讀再寫）
    from reach_video.services.director import get_project
    dp = get_project(principal, dp_id)
    payload["provenance"] = {"origin": "template", "template_id": row["id"],
                             "kind": (payload.get("provenance") or {}).get("kind", "creative")}
    dp2 = update_project(principal, dp_id, {"visual_bible": payload}, dp["rev"])
    return {"visual_bible_rev": dp2["rev"]}
