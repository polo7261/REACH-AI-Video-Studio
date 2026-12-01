"""Director Application Service（M1）：DirectorProject 與實體 CRUD。

- 儲存：`data/director/<dp_id>.json`（namespace="director"，見 store.load_document）。
- 授權：一律經 `services.authz.authorize`（allowlist ∩ workspace.authorize）；dev 匿名模式
  （無 DATABASE_URL 且 APP_ENV=development）比照既有 S1 行為略過授權。
- 併發：寫入在 `document_lock` 內「重讀 → 驗 revision → 變更 → save_document」。
"""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from reach_video import store, workspace

from . import authz

NS = "director"

# entity_type -> (container_key, id_field, id_prefix)。§3 實體＋§1.1 ID 格式。
LIST_ENTITIES: dict[str, tuple[str, str, str]] = {
    "source_documents": ("source_documents", "id", "src"),
    "shots": ("shots", "shot_id", "sh"),
    "characters": ("characters", "character_id", "chr"),
    "scenes": ("scenes", "scene_id", "scn"),
    "storyboards": ("storyboards", "storyboard_id", "sb"),
    "narration": ("narration", "narration_id", "nar"),
    "skill_references": ("skill_references", "id", "skr"),
}

# 單例區塊（匯入 merge 與 GET 摘要使用；M1 不提供個別 REST 更新端點）
SINGLETONS = ("script", "visual_bible", "model_preferences", "production_settings")

DEFAULT_TARGET = {"aspect_ratio": "16:9", "fps": "24000/1001", "duration_target": "90/1"}


class DirectorError(Exception):
    """Director service 錯誤（status/code/message），由 app 統一錯誤 handler 轉 JSON。"""
    def __init__(self, status: int, code: str, message: str = ""):
        super().__init__(message or code)
        self.status, self.code, self.message = status, code, message


class RevisionConflict(DirectorError):
    def __init__(self, current_revision: int, entity: Optional[str] = None):
        self.current_revision = current_revision
        self.entity = entity
        super().__init__(409, "conflict", f"revision 不符（目前 {current_revision}）")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _dev_anonymous() -> bool:
    from reach_video.iam import db
    return (not db.configured()) and os.environ.get("APP_ENV", "production") == "development"


def _visible_wids(principal: authz.Principal) -> Optional[set[str]]:
    """本人可見 workspace 集合；None = 不過濾（僅 dev 匿名）。

    §5.1：清單型 API 也以「allowlist ∩ 即時成員資格」過濾，不得先取再濾。
    非 dev 且無 user → 回空集合（fail-closed，不依賴 IAM gate）。
    """
    if _dev_anonymous():
        return None
    if principal.user_id is None:
        return frozenset()
    wids = set(workspace._roles_of(principal.user_id).keys())
    if principal.workspace_allowlist is not None:
        wids &= principal.workspace_allowlist
    return wids


def _require(principal: authz.Principal, action: str, dp: dict) -> None:
    """以 dp 現值做授權；dev 匿名略過（比照 app._ws_reverify）。"""
    if _dev_anonymous():
        return
    wid = dp.get("workspace_id")
    if wid is None:
        raise workspace.not_found()
    authz.authorize(principal, action, wid)


def _load(dp_id: str) -> dict:
    try:
        return store.load_document(NS, dp_id)
    except ValueError as exc:
        raise workspace.not_found() from exc


def media_root(dp_id: str) -> Path:
    """Director 媒體根（data/media/director/<dp_id>/）。"""
    d = store.MEDIA / "director" / dp_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def _entity_spec(entity_type: str) -> tuple[str, str, str]:
    if entity_type not in LIST_ENTITIES:
        raise DirectorError(400, "unknown_entity_type", f"未知實體型別 {entity_type}")
    return LIST_ENTITIES[entity_type]


def _check_revision(current: int, expected: Optional[int]) -> None:
    if expected is None:
        raise DirectorError(400, "missing_expected_revision", "更新需帶 expected_revision")
    try:
        exp = int(expected)
    except (TypeError, ValueError):
        # r2-medium-3：集中型別驗證——非整數 422，不得落入未處理 ValueError（REST 500）
        raise DirectorError(422, "invalid_expected_revision", "expected_revision 須為整數")
    if int(current or 0) != exp:
        raise RevisionConflict(int(current or 0))


def _stamp(entity: dict, user_id: Optional[int], create: bool, origin: str = "user",
           base_revision: Optional[int] = None) -> None:
    now = _now()
    entity["updated_at"] = now
    entity["updated_by"] = user_id
    if create:
        entity["revision"] = int(entity.get("revision") or 0)
        entity.setdefault("created_at", now)
        entity.setdefault("created_by", user_id)
        entity.setdefault("origin", origin)
    else:
        # F-03：一律「鎖內既有版本 + 1」，忽略輸入 payload 的 revision（併發保護）
        base = int(base_revision) if base_revision is not None else int(entity.get("revision") or 0)
        entity["revision"] = base + 1


def _empty_document(dp_id: str, title: str, workspace_id: Optional[str],
                    created_by: Optional[int], target: Optional[dict]) -> dict:
    doc: dict = {
        "id": dp_id,
        "type": "director_project",
        "workspace_id": workspace_id,
        "title": title,
        "status": "active",
        "target": target or dict(DEFAULT_TARGET),
        "rev": 0,
        "created_by": created_by,
        "created_at": _now(),
        "updated_at": _now(),
        "import_receipts": {},
    }
    for key in LIST_ENTITIES:
        doc[key] = []
    doc["script"] = None
    doc["visual_bible"] = None
    doc["model_preferences"] = None
    doc["production_settings"] = {}
    return doc


def create_project(principal: authz.Principal, *, title: str,
                   workspace_id: Optional[str] = None, target: Optional[dict] = None) -> dict:
    created_by = principal.user_id
    if not _dev_anonymous() and created_by is None:
        raise workspace.not_found()
    wid: Optional[str]
    if _dev_anonymous() or created_by is None:
        wid = None
    elif workspace_id:
        authz.authorize(principal, "write", workspace_id)
        wid = workspace_id
    else:
        me = workspace.personal_workspace(created_by)
        if me is None:
            raise DirectorError(409, "personal_workspace_missing", "個人工作區尚未建立")
        # F-06：personal 分支同樣過 authz 交集（allowlist ∩ 即時成員）
        authz.authorize(principal, "write", me["id"])
        wid = me["id"]
    dp_id = new_id("dp")
    doc = _empty_document(dp_id, title, wid, created_by, target)
    return store.save_document(NS, dp_id, doc, create=True)


def get_project(principal: authz.Principal, dp_id: str) -> dict:
    dp = _load(dp_id)
    _require(principal, "read", dp)
    return dp


def list_projects(principal: authz.Principal) -> list[dict]:
    wids = _visible_wids(principal)
    out: list[dict] = []
    root = store.DIRECTOR
    for path in sorted(root.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            dp = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if wids is not None and dp.get("workspace_id") not in wids:
            continue
        out.append({
            "id": dp.get("id"),
            "title": dp.get("title"),
            "workspace_id": dp.get("workspace_id"),
            "status": dp.get("status"),
            "target": dp.get("target"),
            "rev": dp.get("rev"),
            "created_at": dp.get("created_at"),
            "updated_at": dp.get("updated_at"),
            "shots": len(dp.get("shots") or []),
            "characters": len(dp.get("characters") or []),
        })
    return out


def update_project(principal: authz.Principal, dp_id: str, patch: dict,
                   expected_revision: Optional[int]) -> dict:
    with store.document_lock(NS, dp_id):
        dp = _load(dp_id)
        _require(principal, "write", dp)
        _check_revision(dp.get("rev"), expected_revision)
        for key in ("title", "status", "target"):
            if key in patch:
                dp[key] = patch[key]
        dp["updated_at"] = _now()
        return store.save_document(NS, dp_id, dp)


def get_entities(principal: authz.Principal, dp_id: str, entity_type: str) -> list[dict]:
    key, _, _ = _entity_spec(entity_type)
    return list((get_project(principal, dp_id).get(key)) or [])


def get_entity(principal: authz.Principal, dp_id: str, entity_type: str, entity_id: str) -> dict:
    key, id_field, _ = _entity_spec(entity_type)
    for e in (get_project(principal, dp_id).get(key) or []):
        if e.get(id_field) == entity_id:
            return e
    raise workspace.not_found()


def upsert_entity(principal: authz.Principal, dp_id: str, entity_type: str, entity: dict,
                  expected_revision: Optional[int] = None) -> dict:
    """依 id 建立或更新單一實體；更新時需 expected_revision（實體 revision）。

    F-05：source_documents 內容不可變——同 id（或 source_id）內容雜湊不同 → 422
    source_immutable；內容相同僅允許 metadata（classification/authority）修改。
    """
    key, id_field, prefix = _entity_spec(entity_type)
    from reach_video.services.package import _source_content_key  # 局部匯入避免循環
    with store.document_lock(NS, dp_id):
        dp = _load(dp_id)
        _require(principal, "write", dp)
        container = dp.setdefault(key, [])
        entity_id = entity.get(id_field)
        idx = next((i for i, e in enumerate(container) if e.get(id_field) == entity_id), None) \
            if entity_id else None
        if idx is None and entity_type == "source_documents":
            sid = entity.get("source_id")
            if sid:
                idx = next((i for i, e in enumerate(container)
                            if e.get("source_id") == sid), None)
        if idx is None:
            if not entity_id:
                entity_id = new_id(prefix)
                entity[id_field] = entity_id
            _stamp(entity, principal.user_id, create=True)
            container.append(entity)
        elif entity_type == "source_documents":
            old = container[idx]
            from reach_video.services.package import _source_immutable_conflict
            if _source_immutable_conflict(old, entity):
                raise DirectorError(422, "source_immutable",
                                    f"source_document {entity.get('source_id') or entity_id} "
                                    "內容不可原地覆寫；修訂請建立新 source_id")
            # r2-high：metadata 修改同樣是寫入——需 expected_revision 並遞增 revision（F-03/F-10）
            _check_revision(old.get("revision"), expected_revision)
            for mk in ("classification", "authority"):
                if mk in entity:
                    old[mk] = entity[mk]
            old["updated_at"] = _now()
            old["updated_by"] = principal.user_id
            old["revision"] = int(old.get("revision") or 0) + 1
            entity = old
        else:
            _check_revision(container[idx].get("revision"), expected_revision)
            _stamp(entity, principal.user_id, create=False,
                   base_revision=int(container[idx].get("revision") or 0))  # F-03
            container[idx] = entity
        store.save_document(NS, dp_id, dp)
    return entity


def delete_entity(principal: authz.Principal, dp_id: str, entity_type: str, entity_id: str,
                  expected_revision: Optional[int] = None) -> dict:
    """刪除實體。F-10：必須帶 expected_revision（實體 revision），鎖內比對——
    不符 409（實體保留）、缺少 422。I4 優先序：非成員／缺實體一律 404（先驗存在與授權，
    才輪到 missing_expected_revision——逐路由矩陣對不存在的 dp 期望 404）。"""
    key, id_field, _ = _entity_spec(entity_type)
    with store.document_lock(NS, dp_id):
        dp = _load(dp_id)
        _require(principal, "delete", dp)
        container = dp.get(key) or []
        idx = next((i for i, e in enumerate(container) if e.get(id_field) == entity_id), None)
        if idx is None:
            raise workspace.not_found()
        if expected_revision is None:
            raise DirectorError(422, "missing_expected_revision", "刪除需帶 expected_revision")
        _check_revision(container[idx].get("revision"), expected_revision)
        container.pop(idx)
        store.save_document(NS, dp_id, dp)
    return dp
