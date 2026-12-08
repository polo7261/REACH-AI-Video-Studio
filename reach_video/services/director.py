"""Director Application Service（M1）：DirectorProject 與實體 CRUD。

- 儲存：`data/director/<dp_id>.json`（namespace="director"，見 store.load_document）。
- 授權：一律經 `services.authz.authorize`（allowlist ∩ workspace.authorize）；dev 匿名模式
  （無 DATABASE_URL 且 APP_ENV=development）比照既有 S1 行為略過授權。
- 併發：寫入在 `document_lock` 內「重讀 → 驗 revision → 變更 → save_document」。
"""
from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from reach_video import store, workspace

from . import authz
from . import schema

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
    def __init__(self, status: int, code: str, message: str = "", payload: Optional[dict] = None):
        super().__init__(message or code)
        self.status, self.code, self.message = status, code, message
        self.payload = payload or {}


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
    _require_wid(principal, action, dp.get("workspace_id"))


def _require_wid(principal: authz.Principal, action: str, wid: Optional[str]) -> None:
    """以 workspace_id 直接授權；dev 匿名略過、未標記 → 404（C1 fail-closed）。"""
    if _dev_anonymous():
        return
    if wid is None:
        raise workspace.not_found()
    authz.authorize(principal, action, wid)


def _read_legacy_readonly(pid: str) -> dict:
    """唯讀取 legacy 專案（M3-r1 A：不得呼叫 store.load_project——其惰性遷移會落盤，
    授權前不得有任何寫入副作用；比照 app._project_ws 直接讀檔＋鎖外記憶體內正規化）。"""
    if not isinstance(pid, str):
        raise DirectorError(404, "not_found", "專案不存在")
    try:
        safe = store._safe(pid)
    except ValueError as exc:
        raise DirectorError(404, "not_found", "專案不存在") from exc
    path = Path(store.PROJECTS) / f"{safe}.json"
    if not path.is_file():
        raise DirectorError(404, "not_found", f"專案 {pid} 不存在")
    try:
        plan = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DirectorError(404, "not_found", "專案檔損毀") from exc
    store._migrate_plan(plan)  # 記憶體內正規化，不落盤
    return plan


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


HISTORY_CAP = 20


def _push_history(dp: dict, container_key: str, old_entity: dict) -> None:
    """M3-2d：實體覆寫前把舊版快照存入 dp["history"][container_key][entity_id]（cap 20）。

    存 list 類的舊版一律放 list 末尾（entity_history 反向讀取＝新→舊）。"""
    if not isinstance(old_entity, dict):
        return
    entity_id = (old_entity.get("shot_id") or old_entity.get("character_id")
                 or old_entity.get("scene_id") or old_entity.get("storyboard_id")
                 or old_entity.get("narration_id") or old_entity.get("source_id")
                 or old_entity.get("id") or "")
    if not entity_id:
        return
    history = dp.setdefault("history", {}).setdefault(container_key, {})
    snapshots = history.setdefault(entity_id, [])
    snapshots.append({
        "revision": int(old_entity.get("revision") or 0),
        "at": old_entity.get("updated_at") or _now(),
        "by": old_entity.get("updated_by"),
        "snapshot": json.loads(json.dumps(old_entity, ensure_ascii=False)),  # 深拷貝
    })
    del snapshots[:-HISTORY_CAP]


def _push_singleton_history(dp: dict, key: str) -> None:
    """M3-2d：singleton（script／visual_bible）覆寫前快照；entity_id 固定為鍵名。"""
    old = dp.get(key)
    if not isinstance(old, dict) or not old:
        return
    history = dp.setdefault("history", {}).setdefault(key, {})
    snapshots = history.setdefault(key, [])
    snapshots.append({
        "revision": int(old.get("revision") or 0),
        "at": old.get("updated_at") or _now(),
        "by": old.get("updated_by"),
        "snapshot": json.loads(json.dumps(old, ensure_ascii=False)),
    })
    del snapshots[:-HISTORY_CAP]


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
    # M3：對話與版本歷史（AI_DIRECTOR_V3.md §3）
    doc["conversations"] = {}
    doc["active_conversation_id"] = None
    doc["history"] = {}  # {container_key: {entity_id: [snapshot, …]}}；現值不重複存
    return doc


def _target_wid_for(principal: authz.Principal, workspace_id: Optional[str]) -> Optional[str]:
    """目標 workspace 解析（M3-r1 A：與 create_project 同語意；回 None＝dev 匿名）。"""
    created_by = principal.user_id
    if not _dev_anonymous() and created_by is None:
        raise workspace.not_found()
    if _dev_anonymous() or created_by is None:
        return None
    if workspace_id:
        return workspace_id
    me = workspace.personal_workspace(created_by)
    if me is None:
        raise DirectorError(409, "personal_workspace_missing", "個人工作區尚未建立")
    return me["id"]


def create_project(principal: authz.Principal, *, title: str,
                   workspace_id: Optional[str] = None, target: Optional[dict] = None) -> dict:
    wid = _target_wid_for(principal, workspace_id)
    if wid is not None:
        authz.authorize(principal, "write", wid)
    dp_id = new_id("dp")
    doc = _empty_document(dp_id, title, wid, principal.user_id, target)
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
        for skey in ("script", "visual_bible"):  # M3-2d：singleton 覆寫前快照
            if skey in patch and patch[skey] != dp.get(skey):
                _push_singleton_history(dp, skey)
        for skey in ("script", "visual_bible", "model_preferences", "production_settings"):
            if skey in patch:
                value = patch[skey]
                if skey in ("script", "visual_bible") and isinstance(value, dict):
                    # M3-r1 M3-06：singleton revision＝鎖內既有值＋1（與清單實體同規則 F-03）
                    value = dict(value)
                    old = dp.get(skey)
                    value["revision"] = int((old or {}).get("revision") or 0) + 1
                dp[skey] = value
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
            _push_history(dp, key, container[idx])  # M3-2d：覆寫前留存舊版快照（cap 20）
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


# ============================================================ M3：對話與非同步 turn
DIRECTOR_V3_MODES: dict[str, str] = {
    # 與 legacy DIRECTOR_MODES 同三模式；V3 額外約定 JSON envelope（_ENVELOPE_PROTOCOL）
    "original": "你是編劇導演。依使用者素材原創劇本與分鏡。",
    "adapt": "你是改編導演。把使用者提供的素材（小說／文章／逐字稿）改編為劇本與分鏡。",
    "direct": "你是直導導演。直接依使用者指示產出分鏡 JSON。",
}

_ENVELOPE_PROTOCOL = (
    "【回覆協定】每次回覆最後必須輸出一個 ```json 區塊，內容為單一 JSON 物件信封：\n"
    '{"response_type":"text|question|proposal|patch|tool_result|error",'
    '"text":"給使用者看的文字",'
    '"question":{"options":["選項"]},'
    '"proposal":{"script":{...},"shots":[...],"characters":[...],"scenes":[...],"visual_bible":{...}},'
    '"error":{"code":"...","message":"..."}}\n'
    "純回覆用 text；需要使用者決策用 question；要寫入專案（劇本/分鏡/角色/場景/視覺聖經）"
    "一律用 proposal，且 id 欄位省略或沿用既有 id（更新既有鏡頭需帶其 revision）。"
)


def _system_prompt(mode: str) -> str:
    desc = DIRECTOR_V3_MODES.get(mode or "original", DIRECTOR_V3_MODES["original"])
    return f"{desc}\n{_ENVELOPE_PROTOCOL}"


def _get_conv(dp: dict, conv_id: str) -> dict:
    conv = (dp.get("conversations") or {}).get(conv_id)
    if conv is None:
        raise DirectorError(404, "not_found", f"對話 {conv_id} 不存在")
    return conv


def create_conversation(principal: authz.Principal, dp_id: str, title: str = "") -> dict:
    with store.document_lock(NS, dp_id):
        dp = _load(dp_id)
        _require(principal, "write", dp)
        now = _now()
        conv = {"id": new_id("conv"), "title": (title or "").strip() or "新對話",
                "messages": [], "turns": {}, "created_at": now, "updated_at": now}
        dp.setdefault("conversations", {})[conv["id"]] = conv
        dp["active_conversation_id"] = conv["id"]
        dp["updated_at"] = now
        store.save_document(NS, dp_id, dp)
    return conv


def list_conversations(principal: authz.Principal, dp_id: str) -> dict:
    dp = get_project(principal, dp_id)
    convs = dp.get("conversations") or {}
    out = [{"id": c.get("id"), "title": c.get("title"),
            "created_at": c.get("created_at"), "updated_at": c.get("updated_at"),
            "message_count": len(c.get("messages") or [])}
           for c in sorted(convs.values(), key=lambda c: c.get("updated_at") or "", reverse=True)]
    return {"active_conversation_id": dp.get("active_conversation_id"), "conversations": out}


def get_conversation(principal: authz.Principal, dp_id: str, conv_id: str) -> dict:
    dp = get_project(principal, dp_id)
    conv = _get_conv(dp, conv_id)
    return conv


def get_turn(principal: authz.Principal, dp_id: str, conv_id: str, turn_id: str) -> dict:
    conv = get_conversation(principal, dp_id, conv_id)
    turn = (conv.get("turns") or {}).get(turn_id)
    if turn is None:
        raise DirectorError(404, "not_found", f"turn {turn_id} 不存在")
    return turn


def _strip_attachment(text: str, attachment: str, attachment_name: str) -> str:
    """附件內容併進 prompt（檔名＋內容截斷 12000 字），與 legacy chat 同策略。"""
    if not attachment:
        return text
    head = f"{attachment_name}：\n" if attachment_name else ""
    return f"{text}\n\n---\n{head}{attachment[:12000]}"


# ============================================================ M3-10：stale worker 回收
STALE_TURN_MESSAGE = "背景 worker 已中斷（服務重啟或寫回失敗），此回合未完成，請重新送出"


def recover_stale_turns() -> int:
    """M3-10：turn 的模型呼叫跑在 daemon thread——服務重啟後 thread 消失，
    running turn 永遠停在 running，前端輪詢 get_turn 無限等待。
    啟動時掃描全部 director 文件，把仍標 running 的 turn 標 failed
    （error="stale_worker" 語義，訊息對人類可讀）。比照 recover_orphan_local_jobs：
    不看時限（啟動當下程序內不可能有活的 turn worker）、單一文件損毀不擋啟動。
    回傳處理筆數。"""
    n = 0
    for f in sorted(store.DIRECTOR.glob("*.json")):
        dp_id = f.stem
        try:
            with store.document_lock(NS, dp_id):
                dp = store.load_document(NS, dp_id)
                changed = False
                now = _now()
                for conv in (dp.get("conversations") or {}).values():
                    conv_changed = False
                    for turn in (conv.get("turns") or {}).values():
                        if turn.get("status") != "running":
                            continue
                        turn["status"] = "failed"
                        turn["error"] = STALE_TURN_MESSAGE
                        turn["finished_at"] = now
                        conv_changed = True
                        n += 1
                    if conv_changed:
                        conv["updated_at"] = now
                        changed = True
                if changed:
                    dp["updated_at"] = now
                    store.save_document(NS, dp_id, dp)
        except Exception:
            continue  # 損毀文件略過，不擋啟動
    return n


def start_turn(principal: authz.Principal, dp_id: str, conv_id: str, *, text: str,
               mode: str = "original", provider: Optional[str] = None,
               model: Optional[str] = None, attachment: str = "",
               attachment_name: str = "", preauth_grant=None) -> dict:
    """M3-2a：建立 turn（status=running）並立即回 turn_id；模型呼叫在 daemon thread。

    失敗（含模型錯誤）→ turn.status=failed＋error；成功 → status=done＋envelope 欄位，
    並把 user／assistant 訊息寫回對話（重新整理不遺失）。
    P1b：preauth_grant 由路由層授權後傳入（thread 不繼承 contextvar）。"""
    text = str(text or "").strip()
    if not text and not attachment:
        raise DirectorError(422, "invalid_turn", "訊息不得為空")
    with store.document_lock(NS, dp_id):
        dp = _load(dp_id)
        _require(principal, "write", dp)
        conv = _get_conv(dp, conv_id)
        turn_id = new_id("turn")
        now = _now()
        conv.setdefault("turns", {})[turn_id] = {
            "id": turn_id, "status": "running",
            "request": {"text": text, "mode": mode, "provider": provider, "model": model,
                        "attachment_name": attachment_name or ""},
            "started_at": now,
        }
        # 使用者訊息先行落盤（turn 失敗也不遺失；M3-2a）
        conv.setdefault("messages", []).append(
            {"role": "user", "content": _strip_attachment(text, attachment, attachment_name),
             "turn_id": turn_id, "at": now})
        # M3-r1 M3-04：建立當下快照「歷史＋本次 user 訊息」——worker 只用快照，
        # 不讀執行當下的完整對話、不重複附加 user 訊息。
        conv["turns"][turn_id]["context_snapshot"] = [
            {"role": m.get("role"), "content": m.get("content")}
            for m in (conv.get("messages") or [])[-20:]]
        # M3-r2 M3-01：base_revision 於建立 turn 當下擷取（與 context_snapshot 同一時點）；
        # worker 完成後只沿用此快照挑選 proposal 目標，不得在模型回覆後重讀現值。
        conv["turns"][turn_id]["base_revision_map"] = _snapshot_base_map(dp)
        conv["updated_at"] = now
        dp["active_conversation_id"] = conv_id
        dp["updated_at"] = now
        store.save_document(NS, dp_id, dp)
    thread = threading.Thread(target=_run_turn,
                              args=(principal, dp_id, conv_id, turn_id, preauth_grant), daemon=True)
    try:
        thread.start()
    except Exception as exc:  # M3-10：thread 起不來（如資源耗盡）→ turn 立刻標 failed，不留 running
        with store.document_lock(NS, dp_id):
            dp = _load(dp_id)
            conv = _get_conv(dp, conv_id)
            turn = conv["turns"][turn_id]
            turn.update({"status": "failed", "error": str(exc)[:300], "finished_at": _now()})
            dp["updated_at"] = _now()
            store.save_document(NS, dp_id, dp)
        raise
    return {"turn_id": turn_id}


def _run_turn(principal: authz.Principal, dp_id: str, conv_id: str, turn_id: str,
              preauth_grant=None) -> None:
    import reach_video.providers as providers
    from reach_video.config import resolve

    if preauth_grant is not None:
        from . import preauth as _preauth_svc
        _preauth_svc.adopt_grant(preauth_grant)  # P1b：worker 帶入授權票（供 providers.chat 出口）

    try:
        with store.document_lock(NS, dp_id):
            dp = _load(dp_id)
            conv = _get_conv(dp, conv_id)
            req = conv["turns"][turn_id]["request"]
            # M3-r1 M3-04：只用建立當下的快照組模型輸入（含本次 user 訊息，不重複附加）
            history = [dict(m) for m in (conv["turns"][turn_id].get("context_snapshot") or [])]
        messages = ([{"role": "system", "content": _system_prompt(req.get("mode") or "original")}]
                    + history)
        provider, model = req.get("provider"), req.get("model")
        if not provider or not model:
            r_provider, r_model = resolve("script", None)
            provider, model = provider or r_provider, model or r_model
        reply = providers.chat(provider, model, messages, max_tokens=8000, timeout=300)
        envelope = parse_envelope(reply)
        with store.document_lock(NS, dp_id):
            dp = _load(dp_id)
            conv = _get_conv(dp, conv_id)
            turn = conv["turns"][turn_id]
            turn.update({
                "status": "done", "finished_at": _now(),
                "response_type": envelope.get("response_type") or "text",
            })
            for key in ("text", "question", "proposal", "patch", "tool_result", "error",
                        "parse_warning"):
                if envelope.get(key) is not None:
                    turn[key] = envelope[key]
            # M3-r2 M3-01：base 沿用建立 turn 當下的快照（start_turn 的 base_revision_map）；
            # 模型回覆後不得重讀現值。舊 turn（無快照）→ 不記 base → 套用時 409 stale_proposal。
            if isinstance(envelope.get("proposal"), dict) and envelope["proposal"]:
                bmap = turn.get("base_revision_map")
                turn["proposal_base"] = _pick_proposal_base(bmap, envelope["proposal"]) \
                    if isinstance(bmap, dict) else None
            now = _now()
            # 使用者訊息已在 start_turn 落盤；此處只補 assistant 回覆
            conv["messages"].append(
                {"role": "assistant", "content": envelope.get("text") or "", "turn_id": turn_id,
                 "response_type": envelope.get("response_type") or "text", "at": now})
            conv["updated_at"] = now
            dp["updated_at"] = now
            store.save_document(NS, dp_id, dp)
    except Exception as exc:  # noqa: BLE001——背景執行緒必須把錯誤寫回 turn
        try:
            with store.document_lock(NS, dp_id):
                dp = _load(dp_id)
                conv = _get_conv(dp, conv_id)
                turn = conv["turns"][turn_id]
                turn["status"] = "failed"
                turn["error"] = str(exc)[:300]
                turn["finished_at"] = _now()
                dp["updated_at"] = _now()
                store.save_document(NS, dp_id, dp)
        except Exception as inner:  # M3-10：連失敗寫回都失敗（文件損毀／磁碟）→ 留 log，
            # 啟動時由 recover_stale_turns 收尾；不留靜默的 running
            print(f"[director] turn {turn_id} 失敗狀態寫回失敗（模型錯誤：{str(exc)[:200]}）：{inner}",
                  flush=True)


# ============================================================ M3-2b：envelope
_TURN_SCHEMA_PATH = Path(schema.SCHEMA_PATH).parents[1] / "director-turn" / "1.json"


def parse_envelope(content: str) -> dict:
    """解析模型回覆的 JSON envelope；不合規 → fallback response_type=text（不靜默：parse_warning）。"""
    raw = (content or "").strip()
    # 先嘗試整段；再取最後一個 ```json 區塊（回覆協定允許正文＋信封）
    candidates = [raw]
    import re
    for block in re.findall(r"```json[^\n]*\n(.*?)(?:```|\Z)", raw, re.S | re.I):
        candidates.append(block.strip())
    for cand in reversed(candidates):
        try:
            obj = json.loads(cand)
        except ValueError:
            continue
        if isinstance(obj, dict) and obj.get("response_type"):
            try:
                schema.Validator(schema.load_schema(_TURN_SCHEMA_PATH)).validate(obj)
            except (schema.ValidationError, OSError) as exc:
                return {"response_type": "text", "text": raw[:20000],
                        "parse_warning": f"envelope 驗證失敗：{exc}"}
            return obj
    return {"response_type": "text", "text": raw[:20000],
            "parse_warning": "回覆不是有效 envelope，已降級為純文字"}


_PROPOSAL_TYPES = ("script", "shots", "characters", "scenes", "visual_bible")
_PROPOSAL_ID_FIELD = {"shots": "shot_id", "characters": "character_id", "scenes": "scene_id"}


def _snapshot_base_map(dp: dict) -> dict:
    """M3-r2 M3-01：建立 turn 當下的全量 base_revision 快照。

    - singleton（script／visual_bible）：一律記現值 revision（無值 → 0）。
    - 陣列實體：所有現存實體的 {id: revision}。"""
    base: dict = {}
    for skey in ("script", "visual_bible"):
        old = dp.get(skey)
        base[skey] = int((old or {}).get("revision") or 0)
    for btype, idf in _PROPOSAL_ID_FIELD.items():
        items = {e.get(idf): int(e.get("revision") or 0)
                 for e in (dp.get(btype) or []) if isinstance(e, dict)}
        if items:
            base[btype] = items
    return base


def _pick_proposal_base(base_map: dict, proposal: dict) -> dict:
    """M3-r2 M3-01：從建立 turn 當下的快照挑出 proposal 目標的 base。

    目標 id 不在快照中（模型幻造 id／模型等待期間新建）→ 記 None（套用時 stale）。"""
    pb: dict = {}
    for skey in ("script", "visual_bible"):
        if isinstance(proposal.get(skey), dict):
            pb[skey] = int(base_map.get(skey) or 0)
    for btype, idf in _PROPOSAL_ID_FIELD.items():
        items = proposal.get(btype)
        if not isinstance(items, list):
            continue
        known = base_map.get(btype) or {}
        for item in items:
            if isinstance(item, dict) and item.get(idf):
                eid = item[idf]
                pb.setdefault(btype, {})[eid] = (
                    int(known[eid]) if eid in known else None)
    return pb


def _proposal_conflicts(dp: dict, proposal: dict, proposal_base: Optional[dict],
                        wanted: list) -> list[dict]:
    """M3-r1/M3-r2 M3-01：逐一比對提案目標的 base_revision；回衝突清單（空＝可套用）。

    M3-r2：base 只信 turn 建立時的快照（無 item revision／現值 fallback）——
    - 目標 id 不在 base 快照 → reason stale_proposal（base 未知，不得套用）；
    - 目標已被刪除 → reason target_deleted（不得復活）；
    - base 與現值不符 → reason revision_conflict。"""
    conflicts: list[dict] = []
    pb = proposal_base or {}
    for btype in wanted:
        payload = proposal.get(btype)
        if payload in (None, [], {}, ""):
            continue
        if btype in ("script", "visual_bible"):
            if isinstance(payload, dict) and btype not in pb:
                conflicts.append({"type": btype, "reason": "stale_proposal"})
                continue
            old = dp.get(btype)
            cur = int((old or {}).get("revision") or 0) if isinstance(old, dict) else 0
            if int(pb[btype]) != cur:
                conflicts.append({"type": btype, "base_revision": int(pb[btype]),
                                  "current_revision": cur, "reason": "revision_conflict"})
            continue
        container = dp.get(btype) or []
        idf = _PROPOSAL_ID_FIELD.get(btype, "")
        cur_map = {e.get(idf): int(e.get("revision") or 0)
                   for e in container if isinstance(e, dict)}
        pb_items = pb.get(btype) if isinstance(pb.get(btype), dict) else {}
        for item in (payload if isinstance(payload, list) else []):
            if not isinstance(item, dict):
                conflicts.append({"type": btype, "reason": "invalid_entity"})
                continue
            eid = item.get(idf)
            if not eid:
                continue  # 建立新實體（無 id → 無 base 概念）
            if eid not in pb_items or pb_items[eid] is None:
                conflicts.append({"type": btype, idf: eid, "reason": "stale_proposal"})
            elif eid not in cur_map:
                conflicts.append({"type": btype, idf: eid, "base_revision": int(pb_items[eid]),
                                  "reason": "target_deleted"})
            elif int(pb_items[eid]) != cur_map[eid]:
                conflicts.append({"type": btype, idf: eid, "base_revision": int(pb_items[eid]),
                                  "current_revision": cur_map[eid], "reason": "revision_conflict"})
    return conflicts


def _validate_proposal_blocks(proposal: dict, wanted: list) -> None:
    """M3-r1 M3-02：套用前完整驗證所有選取內容（production-package 實體 schema）。

    任何一項不合法 → DirectorError 422；呼叫端保證此時零寫入。"""
    prod = schema.load_schema()  # production-package/1.json
    defs = prod.get("$defs") or {}
    v = schema.Validator(prod)
    singular = {"shots": "shot", "characters": "character", "scenes": "scene"}
    errors: list[str] = []
    for btype in wanted:
        payload = proposal.get(btype)
        if payload in (None, [], {}, ""):
            continue
        if btype in ("script", "visual_bible"):
            if isinstance(payload, dict):
                errors += [f"proposal.{btype}{e}" for e in v.errors_for(payload, defs[btype])]
        else:
            sub = defs[singular[btype]]
            items = payload if isinstance(payload, list) else [payload]
            for i, item in enumerate(items):
                errors += [f"proposal.{btype}/{i}{e}" for e in v.errors_for(item, sub)]
    if errors:
        raise DirectorError(422, "invalid_proposal", "proposal 驗證失敗：" + "；".join(errors[:10]))


def _base_exp(block_type: str, entity: dict, pbase: Optional[dict]) -> Optional[int]:
    """M3-r1 M3-01：套用單一實體時的 expected_revision——turn 記錄的 base 優先，
    其次提案實體自帶 revision；新實體（無 id）→ None（建立）。"""
    idf = _PROPOSAL_ID_FIELD.get(block_type, "")
    eid = entity.get(idf)
    if eid and pbase and isinstance(pbase.get(block_type), dict) and eid in pbase[block_type]:
        return int(pbase[block_type][eid])
    exp = entity.get("revision")
    return None if exp is None else int(exp)


def _strip_fact_confirmed(entity: dict) -> dict:
    """M3-r2：`provenance.fact_confirmed` 只能由 `confirm_facts`（確認 API）產生——
    模型輸出若自帶該欄位，於套用前剝除（避免模型偽造「已核實」狀態）。"""
    prov = entity.get("provenance")
    if isinstance(prov, dict) and "fact_confirmed" in prov:
        entity = dict(entity)
        prov = dict(prov)
        prov.pop("fact_confirmed", None)
        entity["provenance"] = prov
    return entity


def _apply_proposal_entities(principal: authz.Principal, dp: dict, proposal: dict,
                             wanted: list) -> list[str]:
    """鎖內套用 proposal 區塊（chat apply 與 SKL-01 匯入共用）。

    呼叫端須已持 document 鎖、已驗證 schema 與衝突；此函式只做套用：
    逐實體 _stamp（create/＋1）、覆寫前 _push_history 快照（M3-2d，可 restore）、
    單例 script／visual_bible 推進 revision。回 applied 型別清單。"""
    applied: list[str] = []
    for block_type in wanted:
        payload = proposal.get(block_type)
        if payload in (None, [], {}, ""):
            continue
        if block_type in ("script", "visual_bible"):
            value = _strip_fact_confirmed(dict(payload or {}))
            prov = value.get("provenance") or {}
            if not prov.get("origin"):
                prov["origin"] = "ai_chat"
            value["provenance"] = prov
            _push_singleton_history(dp, block_type)  # 覆寫前快照（M3-2d）
            old = dp.get(block_type)
            value["revision"] = int((old or {}).get("revision") or 0) + 1  # M3-06
            dp[block_type] = value
            applied.append(block_type)
        else:
            idf = _PROPOSAL_ID_FIELD.get(block_type, "")
            prefix = LIST_ENTITIES[block_type][2]
            container = dp.setdefault(block_type, [])
            for entity in (payload if isinstance(payload, list) else []):
                entity = _strip_fact_confirmed(dict(entity))
                prov = entity.get("provenance") or {}
                if not prov.get("origin"):
                    prov["origin"] = "ai_chat"
                entity["provenance"] = prov
                eid = entity.get(idf)
                idx = next((i for i, e in enumerate(container)
                            if e.get(idf) == eid), None) if eid else None
                if idx is None:
                    if not eid:
                        eid = new_id(prefix)
                        entity[idf] = eid
                    _stamp(entity, principal.user_id, create=True)
                    container.append(entity)
                else:
                    _push_history(dp, block_type, container[idx])  # 覆寫前快照（M3-2d）
                    _stamp(entity, principal.user_id, create=False,
                           base_revision=int(container[idx].get("revision") or 0))  # F-03
                    container[idx] = entity
            applied.append(block_type)
    dp["updated_at"] = _now()
    return applied


# ============================================================ M3-r2 M3-05：捨棄 proposal
def discard_proposal(principal: authz.Principal, dp_id: str, conv_id: str, turn_id: str,
                     types: Optional[tuple] = None) -> dict:
    """捨棄 turn 的 proposal（部分或全部）——狀態持久化在 turn 上（discarded_receipts，
    與 applied_receipts 同構），UI 重新開啟對話依此還原「已捨棄」狀態，不再呈現操作按鈕
    （M3-05：原捨棄只在前端記憶，重新整理又出現）。

    - 幂等：重複捨棄同型別不再記收據、回 discarded=[]（與 apply 的 409 不同——
      捨棄無副作用，重送無需拒絕）。
    - ``types`` 指定型別須存在於 proposal（否則 422）；未指定 → 全部。"""
    get_turn(principal, dp_id, conv_id, turn_id)  # 鎖外先擋 404
    with store.document_lock(NS, dp_id):
        dp = _load(dp_id)
        _require(principal, "write", dp)
        turn = (_get_conv(dp, conv_id).get("turns") or {}).get(turn_id)
        if turn is None:
            raise DirectorError(404, "not_found", f"turn {turn_id} 不存在")
        if turn.get("status") != "done":
            raise DirectorError(422, "invalid_turn", "此 turn 尚未完成，無法捨棄提案")
        proposal = turn.get("proposal")
        if not isinstance(proposal, dict) or not proposal:
            raise DirectorError(422, "invalid_proposal", "此 turn 沒有 proposal 可捨棄")
        present = [t for t in _PROPOSAL_TYPES if proposal.get(t) not in (None, [], {}, "")]
        if types is None:
            targets = present
        else:
            wanted = [t for t in _PROPOSAL_TYPES if t in types]
            missing = sorted(set(wanted) - set(present))
            if missing:
                raise DirectorError(422, "invalid_types",
                                    f"proposal 沒有這些型別：{', '.join(missing)}")
            targets = wanted
        discarded = {t for r in (turn.get("discarded_receipts") or [])
                     for t in (r.get("types") or [])}
        newly = [t for t in targets if t not in discarded]
        out = dp
        if newly:
            turn.setdefault("discarded_receipts", []).append({"at": _now(), "types": newly})
            turn["updated_at"] = _now()
            dp["updated_at"] = _now()
            out = store.save_document(NS, dp_id, dp)
    return {"discarded": newly, "rev": out["rev"]}


def apply_proposal(principal: authz.Principal, dp_id: str, conv_id: str, turn_id: str,
                   types: Optional[tuple] = None) -> dict:
    """把 turn 的 proposal 部分套用到專案（AI_DIRECTOR_V3.md：部分套用、產生新 revision）。

    M3-r1 M3-03：整批原子——同一把 document 鎖內先驗證全部（schema、base_revision），
    全部通過才在記憶體套用並一次 save_document；任一衝突 → 409（payload.conflicts 逐項、
    零寫入）。
    M3-09：鎖內重讀 turn 與收據——同 turn 的已套型別重送 → 409 already_applied
    （新建實體無 revision 可擋，重送會再建一批重複實體）；部分套用（其餘型別）仍允許。
    內容與收據合併為同一次 save_document（原兩次：中間崩潰會「內容已套但無收據」，
    且 rev 一次 apply 跳兩級）。"""
    get_turn(principal, dp_id, conv_id, turn_id)  # 鎖外先擋 404（訊息語義同 get_turn）
    wanted = list(_PROPOSAL_TYPES) if types is None else [t for t in _PROPOSAL_TYPES if t in types]
    with store.document_lock(NS, dp_id):
        dp = _load(dp_id)
        _require(principal, "write", dp)  # 授權先於驗證（I4）
        turn = (_get_conv(dp, conv_id).get("turns") or {}).get(turn_id)
        if turn is None:
            raise DirectorError(404, "not_found", f"turn {turn_id} 不存在")
        proposal = turn.get("proposal")
        if not isinstance(proposal, dict) or not proposal:
            raise DirectorError(422, "invalid_proposal", "此 turn 沒有可套用的 proposal")
        # M3-r2 M3-01：建立 turn 當下的 base 快照（worker 一定寫入本 key——
        # 純建立提案可能為空 dict，但 key 必存在；舊資料（無 key／None）→ stale_proposal）
        if "proposal_base" not in turn or turn.get("proposal_base") is None:
            raise DirectorError(409, "stale_proposal",
                                "此提案缺少 base_revision 快照（舊資料），請重新產生")
        # M3-09：收據在鎖內重讀（並行重送的第二個請求會看到第一個請求剛寫入的收據）。
        # 去重以「proposal 實際含內容的型別」為準（wanted 可能含 proposal 沒有的型別）。
        present = [t for t in wanted if proposal.get(t) not in (None, [], {}, "")]
        applied_types = {t for r in (turn.get("applied_receipts") or [])
                         for t in (r.get("types") or [])}
        newly = [t for t in present if t not in applied_types]
        if present and not newly:
            raise DirectorError(409, "already_applied",
                                "此提案所選類型已全部套用，不可重複套用")
        _validate_proposal_blocks(proposal, newly)  # M3-02：不合法 → 422（尚未寫入）
        conflicts = _proposal_conflicts(dp, proposal, turn["proposal_base"], newly)  # M3-01
        if conflicts:
            raise DirectorError(409, "conflict", "proposal 與現值衝突",
                                payload={"conflicts": conflicts})
        applied = _apply_proposal_entities(principal, dp, proposal, newly)
        # M3-r1 M3-05 / M3-09：套用收據記在 turn 上（UI 依此還原操作區狀態），
        # 與內容同一次 save——rev 為本次寫入後的最終 revision。
        turn.setdefault("applied_receipts", []).append(
            {"at": _now(), "types": list(applied), "rev": int(dp.get("rev") or 0) + 1})
        out = store.save_document(NS, dp_id, dp)
    return {"applied": applied, "skipped": [], "rev": out["rev"], "conflicts": []}


# ============================================================ SKL-01：S3 分鏡匯入
def _import_entity_conflicts(dp: dict, proposal: dict, wanted: list) -> list[dict]:
    """直接匯入的衝突檢查（無 turn／base 快照；鎖內原子的「以現值為 base」語意）。

    - 提案實體自帶 ``revision``（同一批分鏡再匯入的舊快照）→ 與現值不符 → revision_conflict。
    - id 不存在 → 新實體，直接建立。
    - 專案層 expected_revision 由呼叫端 _check_revision 先行擋（409 同型）。
    """
    conflicts: list[dict] = []
    for btype in wanted:
        items = proposal.get(btype)
        if items in (None, [], {}, "") or btype in ("script", "visual_bible"):
            continue
        idf = _PROPOSAL_ID_FIELD.get(btype, "")
        cur_map = {e.get(idf): int(e.get("revision") or 0)
                   for e in (dp.get(btype) or []) if isinstance(e, dict)}
        for item in (items if isinstance(items, list) else []):
            if not isinstance(item, dict):
                conflicts.append({"type": btype, "reason": "invalid_entity"})
                continue
            eid = item.get(idf)
            if not eid or eid not in cur_map:
                continue
            if item.get("revision") is None:
                continue  # 無帶 base revision → 以現值為 base（鎖內原子，無競態窗）
            if int(item["revision"]) != cur_map[eid]:
                conflicts.append({"type": btype, idf: eid,
                                  "base_revision": int(item["revision"]),
                                  "current_revision": cur_map[eid],
                                  "reason": "revision_conflict"})
    return conflicts


def _parse_or_422(proposal_text: str) -> dict:
    from reach_video.services import storyboard_import as _sb
    try:
        return _sb.parse_storyboard(proposal_text or "")
    except _sb.StoryboardParseError as exc:
        raise DirectorError(422, "invalid_storyboard", f"S3 分鏡解析失敗：{exc}") from exc


def _sb_counts(proposal: dict) -> dict:
    return {t: len(proposal[t]) for t in ("shots", "characters", "scenes")
            if proposal.get(t)}


def import_storyboard(principal: authz.Principal, dp_id: str, *,
                      proposal_text: Optional[str] = None,
                      proposal: Optional[dict] = None,
                      expected_revision: Optional[int] = None,
                      dry_run: bool = False,
                      title: str = "") -> dict:
    """SKL-01：chaoge-storyboard S3 分鏡文字 → proposal → 既有 apply 流程匯入。

    - ``proposal_text``：S3 逐鏡塊／分鏡表原文（解析失敗 → 422 invalid_storyboard）；
      ``proposal``：已轉換的 proposal dict（shots／characters／scenes）。
    - ``dp_id``="new"/""/None → 建新導演專案（title 或預設）；既有專案需 ``expected_revision``
      （缺漏 400、不符 409，同 package 匯入慣例）。
    - 套用走與 chat apply 相同原語：schema 驗證 422、衝突 409 零寫入、逐實體 history
      快照（可 restore）、原子 save；收據記 dp["import_receipts"]（package 匯入同欄位）。
    - dry_run=True：回解析結果＋衝突預覽，不落盤（含不建新專案）。
    - 順序（I4）：既有專案授權先於解析——非成員 404，不得先 422。
    """
    create_new = dp_id in (None, "", "new", "null")
    proposal = proposal if isinstance(proposal, dict) else None
    if proposal is not None and not any(
            proposal.get(t) for t in ("shots", "characters", "scenes")):
        raise DirectorError(422, "invalid_storyboard", "proposal 沒有可匯入的分鏡內容")
    if proposal is None and create_new:
        # 建立路徑（授權目標是新建的個人工作區）：解析先行，失敗 422、不落任何檔
        proposal = _parse_or_422(proposal_text)
        if not any(proposal.get(t) for t in ("shots", "characters", "scenes")):
            raise DirectorError(422, "invalid_storyboard", "proposal 沒有可匯入的分鏡內容")
    if create_new and dry_run:  # 預覽不建專案
        return {"dry_run": True, "project_id": "new", "conflicts": [],
                "proposal": proposal, "counts": _sb_counts(proposal)}
    if create_new:
        dp_doc = create_project(principal, title=title or "S3 分鏡匯入")
        dp_id = dp_doc["id"]
    with store.document_lock(NS, dp_id):
        dp = _load(dp_id)
        _require(principal, "write", dp)  # 授權先於驗證（I4）——含解析（非成員 404，不得 422）
        if proposal is None:
            proposal = _parse_or_422(proposal_text)
            if not any(proposal.get(t) for t in ("shots", "characters", "scenes")):
                raise DirectorError(422, "invalid_storyboard", "proposal 沒有可匯入的分鏡內容")
        if not create_new:
            _check_revision(dp.get("rev"), expected_revision)  # 同 package 匯入慣例（缺漏 400）
        wanted = [t for t in _PROPOSAL_TYPES
                  if proposal.get(t) not in (None, [], {}, "")]
        _validate_proposal_blocks(proposal, wanted)  # M3-02：不合法 → 422（尚未寫入）
        conflicts = _import_entity_conflicts(dp, proposal, wanted)
        counts = _sb_counts(proposal)
        if dry_run:
            return {"dry_run": True, "project_id": dp_id, "conflicts": conflicts,
                    "proposal": proposal, "counts": counts}
        if conflicts:
            raise DirectorError(409, "conflict", "proposal 與現值衝突",
                                payload={"conflicts": conflicts})
        rev_before = int(dp.get("rev") or 0)
        applied = _apply_proposal_entities(principal, dp, proposal, wanted)
        import_id = new_id("imp")
        dp.setdefault("import_receipts", {})[import_id] = {
            "import_id": import_id,
            "source": "chaoge_storyboard",
            "created": counts,
            "updated": {},
            "revision_after": rev_before + 1,
            "committed_at": _now(),
        }
        out = store.save_document(NS, dp_id, dp)
        if out.get("rev") != rev_before + 1:
            dp.setdefault("import_receipts", {})[import_id]["revision_after"] = out["rev"]
            out = store.save_document(NS, dp_id, dp)
    return {"applied": applied, "skipped": [], "rev": out["rev"], "conflicts": [],
            "project_id": dp_id, "counts": counts, "proposal": proposal}


# ============================================================ M3-2d：歷史與 diff
def entity_history(principal: authz.Principal, dp_id: str, entity_type: str,
                   entity_id: str) -> list[dict]:
    """實體（或 singleton script／visual_bible）歷史快照，新→舊（不含現值）。"""
    if entity_type in ("script", "visual_bible"):
        key = entity_type
    else:
        key, _, _ = _entity_spec(entity_type)
    dp = get_project(principal, dp_id)
    snapshots = (dp.get("history") or {}).get(key, {}).get(entity_id) or []
    return list(reversed(snapshots))


def entity_diff(principal: authz.Principal, dp_id: str, entity_type: str, entity_id: str,
                rev_a: int, rev_b: Optional[int] = None) -> list[dict]:
    """欄位級差異：rev_a 對 rev_b（None＝現值）。回 [{field, old, new}]（忽略 revision 簿記欄位）。

    舊版來源 history 快照（cap 20）；rev_b=None 時 new 側取現值。找不到對應版本 → 404。"""
    if entity_type == "script":
        key, entity_key = "script", "script"
    else:
        key, id_field, _ = _entity_spec(entity_type)
        entity_key = entity_id
    dp = get_project(principal, dp_id)
    snapshots = (dp.get("history") or {}).get(key, {}).get(entity_key) or []
    old = next((s["snapshot"] for s in snapshots if int(s.get("revision") or 0) == int(rev_a)), None)
    if old is None:
        raise DirectorError(404, "not_found", f"歷史版本 rev={rev_a} 不存在")
    if rev_b is None:
        if entity_type == "script":
            new = dp.get("script") or {}
        else:
            new = get_entity(principal, dp_id, entity_type, entity_id)
    else:
        new = next((s["snapshot"] for s in snapshots if int(s.get("revision") or 0) == int(rev_b)),
                   None)
        if new is None:
            raise DirectorError(404, "not_found", f"歷史版本 rev={rev_b} 不存在")
    ignore = {"revision", "updated_at", "updated_by"}
    fields = sorted((set(old) | set(new)) - ignore)
    out = []
    for f in fields:
        ov, nv = old.get(f), new.get(f)
        if ov is None and (nv == "" or nv is None):
            continue  # null ↔ 空值不算差異（降低 diff 噪音）
        if json.dumps(ov, ensure_ascii=False, sort_keys=True, default=str) != \
                json.dumps(nv, ensure_ascii=False, sort_keys=True, default=str):
            out.append({"field": f, "old": ov, "new": nv})
    return out


# ============================================================ M3-2e：事實確認／Skill stale／升級
def confirm_facts(principal: authz.Principal, dp_id: str, entity_type: str, entity_id: str,
                  expected_revision: int) -> dict:
    """事實確認：provenance.kind=fact 的實體由使用者按「已核實」→ provenance.fact_confirmed={at, by}。

    kind≠fact → 422（創意內容無需確認）。"""
    entity = get_entity(principal, dp_id, entity_type, entity_id)
    kind = (entity.get("provenance") or {}).get("kind")
    if kind != "fact":
        raise DirectorError(422, "not_a_fact",
                            f"provenance.kind={kind}（非 fact）無需事實確認")
    entity = dict(entity)
    prov = dict(entity.get("provenance") or {})
    prov["fact_confirmed"] = {"at": _now(), "by": principal.user_id, "kind": "fact"}
    entity["provenance"] = prov
    return upsert_entity(principal, dp_id, entity_type, entity,
                         expected_revision=expected_revision)


def _skill_file_sha(skill_root: Path, slug: str) -> Optional[str]:
    """掃 skill 目錄（<root>/<category>/<slug>/SKILL.md）取現值 sha256（與 reach_mcp 同構）。"""
    import hashlib
    root = Path(skill_root)
    if not root.is_dir():
        return None
    for cat in sorted(root.iterdir()):
        if not cat.is_dir():
            continue
        path = cat / slug / "SKILL.md"
        if path.is_file():
            return hashlib.sha256(path.read_bytes()).hexdigest()
    return None


def skill_stale(principal: authz.Principal, dp_id: str,
                skill_root: Optional[Path] = None) -> list[dict]:
    """M3-2e：比對 skill_references[].sha256 與 skill 檔現值；不一致（或檔案消失）→ stale=true。"""
    if skill_root is None:
        skill_root = Path(__file__).resolve().parents[2] / "skill"
    refs = get_entities(principal, dp_id, "skill_references")
    out = []
    for ref in refs:
        current = _skill_file_sha(skill_root, ref.get("slug") or "")
        out.append({
            "id": ref.get("id"), "slug": ref.get("slug"), "version": ref.get("version"),
            "sha256": ref.get("sha256"), "current_sha256": current,
            "stale": current is None or (ref.get("sha256") or "") != current,
        })
    return out


def _legacy_shot_to_v3(s: dict) -> dict:
    """M3-r1 M3-07：legacy _wb_clean_shots 產物 → V3 Shot（production-package schema 合規）。

    - shot_id 沿用既有（穩定）；缺 id 時新簽。
    - desc→description、negative→negative_prompt、camera 字串→{"notes": 字串}、
      seconds(int)→duration_estimate 有理數字串。
    - 移除 schema 不允許的 key（image/video/audio/*_versions/active_*/status/desc/negative/seconds）。"""
    cam = s.get("camera")
    camera = cam if isinstance(cam, dict) else ({"notes": str(cam)[:300]} if str(cam or "").strip() else {})
    try:
        duration = f"{max(1, int(float(s.get('seconds') or 5)))}/1"
    except (TypeError, ValueError):
        duration = "5/1"
    return {
        "shot_id": str(s.get("shot_id")) if s.get("shot_id") else new_id("sh"),
        "title": str(s.get("title") or "")[:300],
        "duration_estimate": duration,
        "description": str(s.get("desc") or "")[:100000],
        "camera": camera,
        "prompt": str(s.get("prompt") or "")[:200000],
        "negative_prompt": str(s.get("negative") or "")[:200000],
        "motion": str(s.get("motion") or "")[:200000],
        "provenance": {"origin": "ai_chat", "kind": "creative"},
        "revision": 0,
    }


def upgrade_from_legacy(principal: authz.Principal, pid: str, conv_id: str,
                        workspace_id: Optional[str] = None) -> dict:
    """M3-2e：Legacy 對話 → DirectorProject（MIGRATION_PLAN §3 冪等升級）。

    - 冪等：同 (pid, conv_id) 已升級過 → 直接回同一 dp（不重複匯入）。
    - 草稿：assistant 訊息的 draft 欄位（legacy _director_parse 產物）→ script／shots 實體，
      provenance origin=ai_chat。
    - migrated_from = {"pid", "conv_id", "legacy_rev"}。"""
    # M3-r1 A：來源唯讀讀取；取得 workspace_id 後先驗「來源 read」與「目標 write」，
    # 兩端都通過才進冪等分支或任何寫入（撤銷後的冪等重送也因此 404）。
    legacy = _read_legacy_readonly(pid)
    _require_wid(principal, "read", legacy.get("workspace_id"))
    target_wid = _target_wid_for(principal, workspace_id)
    if target_wid is not None:  # dev 匿名（None）跳過預檢；create_project 內同樣略過
        authz.authorize(principal, "write", target_wid)
    # 冪等：掃現有 dp（授權已通過）
    for item in list_projects(principal):
        if item.get("id"):
            full = _load(item["id"])
            mf = full.get("migrated_from") or {}
            try:
                _require(principal, "read", full)
            except DirectorError:
                continue
            if mf.get("pid") == pid and mf.get("conv_id") == conv_id:
                return full
    director_data = legacy.get("director") or {}
    conv = (director_data.get("conversations") or {}).get(conv_id)
    if conv is None:
        raise DirectorError(404, "not_found", f"Legacy 對話 {conv_id} 不存在")
    dp = create_project(principal, title=conv.get("title") or legacy.get("name") or "升級專案",
                        workspace_id=target_wid or workspace_id)
    now = _now()
    conv_new = {"id": new_id("conv"), "title": conv.get("title") or "新對話",
                "messages": [], "turns": {}, "created_at": now, "updated_at": now,
                "migrated_from": {"pid": pid, "conv_id": conv_id}}
    script = None
    shots: list[dict] = []
    for m in (conv.get("messages") or []):
        conv_new["messages"].append({"role": m.get("role"), "content": m.get("content") or "",
                                     "at": m.get("at") or now, "origin": "legacy"})
        draft = m.get("draft")
        if isinstance(draft, dict):
            # M3-r1 M3-07：draft.script 為字串（真實 _director_parse 輸出）→ V3 script；
            # 相容舊 dict 形狀（content）。
            if isinstance(draft.get("script"), str) and draft["script"].strip():
                script = {"format": "script_v1", "body": draft["script"],
                          "provenance": {"origin": "ai_chat", "kind": "creative"},
                          "revision": 0}
            elif isinstance(draft.get("script"), dict) and (draft["script"].get("content") or "").strip():
                script = {"format": "script_v1", "body": str(draft["script"]["content"]),
                          "provenance": {"origin": "ai_chat", "kind": "creative"},
                          "revision": 0}
            for s in (draft.get("shots") or []):
                if isinstance(s, dict) and (s.get("title") or s.get("desc") or s.get("prompt")):
                    shots.append(_legacy_shot_to_v3(s))
    with store.document_lock(NS, dp["id"]):
        full = _load(dp["id"])
        _require(principal, "write", full)
        full["conversations"] = {conv_new["id"]: conv_new}
        full["active_conversation_id"] = conv_new["id"]
        full["migrated_from"] = {"pid": pid, "conv_id": conv_id,
                                 "legacy_rev": legacy.get("revision")}
        if script is not None:
            full["script"] = script
        if shots:
            full["shots"] = shots
        full["updated_at"] = now
        out = store.save_document(NS, dp["id"], full)
    return out
