"""JSON 檔案儲存（專案、任務）。原子寫入，不覆寫他人專案目錄。"""

from __future__ import annotations

import contextlib
import json
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

from .config import DIRECTOR, JOBS, MEDIA, PROJECTS

try:  # POSIX（macOS／Linux 部署）；其他平台退回只有程序內鎖
    import fcntl as _fcntl
except ImportError:  # pragma: no cover
    _fcntl = None


class ProjectMissingError(ValueError):
    """save_project：非首次建立（create=False）時鎖內重讀不到現檔（不存在或 JSON 損毀）。

    繼承 ValueError，與 load_project 的 FileNotFoundError 同被 app 端
    ``except (FileNotFoundError, ValueError)`` → 404 慣例涵蓋；語義是「不得藉寫回
    重建已 hard-delete／損毀的專案」（設計 §3.1：唯一「現檔不存在→寫入」例外是首次建立）。
    """


def _safe(pid: str) -> str:
    if not re.fullmatch(r"[a-f0-9]{10}", pid or ""):
        raise ValueError("invalid project id")
    return pid


# M1：document 命名空間（save_document／load_document）。與 PROJECTS（pid 10 hex）分離，
# list_projects() 只 glob PROJECTS，故 Director 專案天然不會混入既有清單。
# 注意：_ns_root 必須在「呼叫時」讀 module global（DIRECTOR），才能被 mock.patch.object
# 指名綁定隔離（比照 store.PROJECTS 的既有測試手法）；模組層 dict 快照會讓 patch 失效。
_NS_ID_RE: dict[str, re.Pattern] = {
    "director": re.compile(r"dp_[a-f0-9]{12}"),
}


def _ns_root(namespace: str) -> Path:
    if namespace == "director":
        return DIRECTOR
    raise ValueError(f"unknown namespace: {namespace}")


def _safe_document(namespace: str, doc_id: str) -> str:
    pat = _NS_ID_RE.get(namespace)
    if pat is None:
        raise ValueError(f"unknown namespace: {namespace}")
    if not pat.fullmatch(doc_id or ""):
        raise ValueError(f"invalid {namespace} id")
    return doc_id


def _document_path(namespace: str, doc_id: str) -> Path:
    return _ns_root(namespace) / f"{_safe_document(namespace, doc_id)}.json"


def _atomic_write(path: Path, obj: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


# per-project 寫入鎖：讓「rev 檢查 → mutate → save」落在同一原子操作範圍。
# 用 RLock（可重入），load_project 的惰性遷移與 caller 的顯式持鎖可安全疊加。
_LOCKS: dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()


# M1-1 跨程序檔案鎖：threading.RLock 只在單一程序內互斥；同一份 data 若有第二個程序
# （另一個 server worker、MCP、CLI 維護腳本）同時寫入，需再疊一層 fcntl.flock。
# flock 以「開啟的檔案描述」為單位，同程序重入時不可重複 flock（會自我死結），
# 因此只在最外層取得、以深度計數釋放；計數只在持有對應 RLock 的執行緒內異動。
_FLOCKS: dict[str, list] = {}  # key -> [fd, depth]


def _lock_path(kind: str, key: str) -> Path:
    if kind == "director":
        root = DIRECTOR
    elif kind == "project":
        root = PROJECTS
    else:
        root = JOBS
    base = root.parent / "locks"
    base.mkdir(parents=True, exist_ok=True)
    return base / f"{kind}-{key}.lock"


@contextlib.contextmanager
def _file_lock(kind: str, key: str) -> Iterator[None]:
    """須在對應 threading.RLock 內呼叫。"""
    if _fcntl is None:
        yield
        return
    slot = _FLOCKS.get(f"{kind}:{key}")
    if slot is not None:  # 同執行緒重入：已持有 flock
        slot[1] += 1
        try:
            yield
        finally:
            slot[1] -= 1
        return
    fd = os.open(_lock_path(kind, key), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        _fcntl.flock(fd, _fcntl.LOCK_EX)
        _FLOCKS[f"{kind}:{key}"] = [fd, 1]
        try:
            yield
        finally:
            del _FLOCKS[f"{kind}:{key}"]
            _fcntl.flock(fd, _fcntl.LOCK_UN)
    finally:
        os.close(fd)


@contextlib.contextmanager
def project_lock(pid: str) -> Iterator[None]:
    pid = _safe(pid)
    with _LOCKS_GUARD:
        lock = _LOCKS.setdefault(pid, threading.RLock())
    with lock, _file_lock("project", pid):
        yield


@contextlib.contextmanager
def document_lock(namespace: str, doc_id: str) -> Iterator[None]:
    """DirectorProject 等 document 命名空間的寫入鎖（threading + fcntl.flock，同 project_lock）。"""
    doc_id = _safe_document(namespace, doc_id)
    with _LOCKS_GUARD:
        lock = _LOCKS.setdefault(f"{namespace}:{doc_id}", threading.RLock())
    with lock, _file_lock(namespace, doc_id):
        yield


def load_document(namespace: str, doc_id: str) -> dict:
    path = _document_path(namespace, doc_id)
    if not path.is_file():
        raise FileNotFoundError(doc_id)
    return json.loads(path.read_text(encoding="utf-8"))


def save_document(namespace: str, doc_id: str, doc: dict, create: bool = False) -> dict:
    """M1-1b：document 通用寫入（沿用 save_project 模式）。

    - 鎖內重讀現檔；``rev`` +1；值未變不寫；現檔不存在／損毀且非 ``create=True`` → raise
      ``ProjectMissingError``（與 save_project 同語義）。
    - ``create=True`` 為首次建立例外（可覆寫損毀檔）；否則不得藉寫回重建 hard-delete 後的 document。
    """
    doc_id = _safe_document(namespace, doc_id)
    path = _document_path(namespace, doc_id)
    with document_lock(namespace, doc_id):
        current: dict | None = None
        if path.is_file():
            try:
                current = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                current = None
        if current is None and not create:
            raise ProjectMissingError(
                f"{namespace} {doc_id}: 現檔不存在或損毀，非首次建立不得寫入")
        if current is not None and doc == current:
            return doc  # 值未變不寫
        doc["rev"] = int(doc.get("rev") or 0) + 1
        _atomic_write(path, doc)
    return doc


def _legacy_version(shot: dict, kind: str, file: str) -> dict:
    """既有素材的穩定 legacy 版本紀錄：identity 確定性、metadata 留空不捏造 generation。"""
    return {
        "asset_version_id": f"av_legacy_{shot.get('shot_id', '')}",
        "generation_id": "",  # 未知，不捏造
        "asset_type": kind,
        "shot_id": shot.get("shot_id"),
        "file": file,
        "source_node_id": None,
        "source_job_id": None,
        "source_asset_version_ids": [],
        "provider": "",
        "model": "",
        "prompt": "",
        "negative": "",
        "params": {},
        "created_at": "",
        "adopted_at": None,
        "adopted_by": None,
    }


def _migrate_plan(plan: dict) -> bool:
    """加法式惰性升級：只補「缺的欄位」，不搬動/不刪任何既有資料。回傳是否變更。

    本階段（B1＋C1a）針對工作台分鏡補 shot_id / video / audio / *_versions、
    active_*_version_id（F09：active 唯一指標，保留 file 為相容 alias），以及既有 active
    素材的 legacy 版本（F13：可穩定回復，不捏造 generation metadata）。"""
    changed = False
    if not isinstance(plan.get("rev"), int) or isinstance(plan.get("rev"), bool):
        plan["rev"] = 0
        changed = True
    sessions = ((plan.get("workbench") or {}).get("sessions")) or {}
    for ss in sessions.values():
        if not isinstance(ss, dict):
            continue
        for shot in (ss.get("shots") or []):
            if not isinstance(shot, dict):
                continue
            if not shot.get("shot_id"):
                shot["shot_id"] = f"sh_{uuid.uuid4().hex[:12]}"
                changed = True
            for kind in ("image", "video", "audio"):
                versions_key = f"{kind}_versions"
                active_key = f"active_{kind}_version_id"
                if kind in ("video", "audio") and kind not in shot:
                    shot[kind] = None
                    changed = True
                if versions_key not in shot:
                    shot[versions_key] = []
                    changed = True
                if not shot.get(active_key):
                    file = shot.get(kind)
                    if isinstance(file, str) and file and not shot.get(versions_key):
                        # 既有 active 素材沒有版本紀錄 → 建立穩定 legacy 版本
                        shot[versions_key] = [_legacy_version(shot, kind, file)]
                        shot[active_key] = shot[versions_key][0]["asset_version_id"]
                        changed = True
                    elif shot.get(versions_key):
                        # 有版本但沒 active 指標 → 由 file 對應；多筆同檔取最後（最新）
                        matches = [v for v in shot[versions_key]
                                   if isinstance(v, dict) and v.get("file") == file]
                        if matches:
                            shot[active_key] = matches[-1].get("asset_version_id")
                            changed = True
    return changed


def save_project(plan: dict, ownership: bool = False, create: bool = False) -> dict:
    """§3.1 ownership 防覆寫：鎖內重讀、合併後原子寫。

    - caller 傳入的 ``workspace_id`` 一律忽略，以鎖內重讀的現檔值為準（ownership 的唯一
      設定入口是首次建立與 §5 移轉，不經一般更新路徑覆寫）。
    - 例外：首次建立（``create=True``——現檔不存在，workspace_id 由伺服器端授權決定後
      寫入，§2.2）與 ``ownership=True``（§5 移轉）。
    - 現檔不存在或 JSON 損毀（鎖內重讀得 ``None``）且非 ``create=True`` → raise
      ``ProjectMissingError``：§3.1 唯一「現檔不存在→寫入」例外是首次建立，其餘呼叫端
      不得藉寫回重建 hard-delete 後的專案（``create=True`` 時視同首次建立，含覆寫損毀檔）。
    - 合併後與現檔完全相同（值未變）→ 不寫、不推進 rev。
    """
    pid = _safe(plan["id"])
    path = PROJECTS / f"{pid}.json"
    with project_lock(pid):
        current: dict | None = None
        if path.is_file():
            try:
                current = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                current = None  # 檔案損毀：視同缺失
        if current is None and not create:
            raise ProjectMissingError(
                f"project {pid}: 現檔不存在或損毀，非首次建立不得寫入（§3.1 防 hard-delete 後重建）")
        if current is not None and not ownership:
            plan["workspace_id"] = current.get("workspace_id")
        if current is not None and plan == current:
            return plan  # 值未變不寫
        plan["rev"] = int(plan.get("rev") or 0) + 1
        _atomic_write(path, plan)
    return plan


def load_project(pid: str, persist_migration: bool = True) -> dict:
    """r1 P2：``persist_migration=False`` 為唯讀載入路徑——記憶體內補齊遷移欄位
    （呼叫端拿到的 plan 形狀與落盤版一致），但不寫回專案檔（匿名／非成員唯讀、
    其他無寫入意圖的讀取路徑用）。"""
    path = PROJECTS / f"{_safe(pid)}.json"
    if not path.is_file():
        raise FileNotFoundError(pid)
    plan = json.loads(path.read_text(encoding="utf-8"))
    if _migrate_plan(plan):
        if not persist_migration:
            return plan
        # 需要遷移：在寫入鎖內重新讀取再遷移，避免並發遷移互相覆寫、shot_id 漂移。
        with project_lock(plan.get("id") or pid):
            fresh = json.loads(path.read_text(encoding="utf-8"))
            if _migrate_plan(fresh):
                _atomic_write(path, fresh)
            return fresh
    return plan


CREATION_SOURCES = ("studio", "workbench", "director", "canvas")

# PUB-01：專案可見性。缺欄位／非法值一律視為 private（向下相容，不搬家、不惰性遷移）。
VISIBILITIES = ("private", "public")


def project_visibility(plan: dict) -> str:
    """專案可見性（唯讀推斷，不寫回專案檔）：明確 visibility 優先，缺欄位＝private。"""
    v = (plan or {}).get("visibility")
    return v if v in VISIBILITIES else "private"


def canvas_has_content(plan: dict) -> bool:
    """D2：畫布有實質內容（node output 或非空 prompt）；空白佔位 N1 不算。"""
    for n in (plan.get("canvas") or {}).get("nodes") or []:
        if not isinstance(n, dict):
            continue
        if n.get("output"):
            return True
        if str(n.get("prompt") or "").strip():
            return True
    return False


def project_creation_source(plan: dict) -> str:
    """專案建立來源（唯讀推斷，不寫回專案檔）。

    明確 creation_source 優先；舊專案：任一 workbench session→workbench（含 skill="" 的自由創作）、
    script.source=workbench→workbench、has_top_shots→studio、has_conv→director、全空→unknown。
    §2 的 has_skill 只認非空 skill，無法辨識舊自由創作；本函式改以「存在 workbench session」
    推斷（新版文件需求），並已在回報列出與 §2 的差異。canvas 為新版畫布直接建立的來源，
    文件 enum 尚未列入。舊 canvas 專案無來源欄位時仍可能落 studio（已知邊界）。
    """
    src = plan.get("creation_source")
    if src in CREATION_SOURCES:
        return src
    sessions = list(_wb_sessions(plan).values())
    has_top_shots = bool(plan.get("shots"))
    has_conv = bool((plan.get("director") or {}).get("conversations"))
    if sessions:
        return "workbench"
    if str((plan.get("script") or {}).get("source") or "") == "workbench":
        return "workbench"
    if has_top_shots:
        return "studio"
    if has_conv:
        return "director"
    return "unknown"


def _wb_sessions(plan: dict) -> dict:
    """workbench sessions 統一成 dict(key→session)；少數舊檔為 list 時以索引為 key。"""
    wb = plan.get("workbench")
    raw = (wb or {}).get("sessions") if isinstance(wb, dict) else None
    if isinstance(raw, dict):
        return {k: v for k, v in raw.items() if isinstance(v, dict)}
    if isinstance(raw, list):  # legacy：舊專案 sessions 為 list——不得讓 GET /api/projects 整份失敗
        return {i: s for i, s in enumerate(raw) if isinstance(s, dict)}
    return {}


def _latest_session(sessions: dict) -> tuple[str | None, dict | None]:
    """最新 workbench session（by updated 欄位）；回傳 (session key, session) 或 (None, None)。"""
    items = [(k, s) for k, s in sessions.items() if isinstance(s, dict)]
    if not items:
        return None, None
    return max(items, key=lambda kv: str(kv[1].get("updated") or kv[1].get("created") or ""))


def _routing(plan: dict) -> dict:
    """路由決策表（smart-project-router.md §2＋社長裁定 fix/workbench-route）：純讀、無副作用。

    以 project_creation_source 的「推斷後來源」驅動（不另寫判定）：
    workbench（自由創作）→ 一律回起點 Skill 工作台＋最新 session（進畫布由工作台
    的「下一步」按鈕決定；last_workspace/last_session_id 只用來還原 sid，不准跳畫布）；
    studio→studio；director→director＋最新 conv；canvas→canvas；unknown→workspace="unknown"
    （§2 rule 7，前端顯示「選擇工作區」提示、卡片仍導 studio）。
    last_workspace 欄位對 studio／director／canvas 專案仍有效（對應內容存在才採納，§2）。

    回傳 {"workspace": enum, "sid": workbench session key 或 None,
          "conv": conversation id 或 None}。
    """
    sessions = {k: v for k, v in _wb_sessions(plan).items() if isinstance(v, dict)}
    latest_sid, _ = _latest_session(sessions)
    director = plan.get("director") if isinstance(plan.get("director"), dict) else {}
    convs = director.get("conversations") or {}
    if isinstance(convs, dict):  # 慣例：conversations 為 dict（id→conv，_director_data）
        conv_items = [c for c in convs.values() if isinstance(c, dict)]
    else:  # 防禦：少數舊檔為 list
        conv_items = [c for c in convs if isinstance(c, dict)]
    active_conv = director.get("active_conversation_id") \
        or (max(conv_items, key=lambda c: str(c.get("updated_at") or c.get("created_at") or "")).get("id") if conv_items else None)

    conv_ids = set(convs.keys()) if isinstance(convs, dict) else {c.get("id") for c in conv_items}
    last_ws = plan.get("last_workspace")
    last_sid = plan.get("last_session_id")
    last_cid = plan.get("last_conversation_id")

    src = project_creation_source(plan)  # 推斷值僅供路由/分區，不寫回（R6）
    if src == "workbench":
        # D 社長裁定（fix/workbench-route）：自由創作一律回起點 Skill 工作台；
        # 畫布有沒有內容都一樣——last_session_id 對應 session 仍在就還原它，
        # 否則最新 session；不論 last_workspace 是 canvas/studio 都不得跳走。
        return {"workspace": "workbench",
                "sid": last_sid if (last_sid and last_sid in sessions) else latest_sid,
                "conv": None}
    # §2 rule 1：last_workspace 有效（對應內容仍存在）→ 直接導該工作區；
    # 內容全空（sessions/conversations 無資料）即失效，回退推斷（r1 finding）
    if last_ws == "workbench" and sessions and (not last_sid or last_sid in sessions):
        # 使用者上次在 Skill 工作台（來源不限）→ 回工作台並還原該 session（原分支保留，
        # codex r1 P2-1：studio/director/canvas 來源＋有效 session 的行為不變）
        return {"workspace": "workbench", "sid": last_sid or latest_sid, "conv": None}
    if last_ws == "director" and conv_items and (not last_cid or last_cid in conv_ids):
        return {"workspace": "director", "sid": None, "conv": last_cid or active_conv}
    if last_ws == "canvas" and canvas_has_content(plan):
        return {"workspace": "canvas", "sid": None, "conv": None}
    if last_ws == "studio" and plan.get("shots"):
        return {"workspace": "studio", "sid": None, "conv": None}

    if src == "director":
        return {"workspace": "director", "sid": None, "conv": active_conv}
    if src == "canvas":
        return {"workspace": "canvas", "sid": None, "conv": None}
    if src not in CREATION_SOURCES and plan.get("primary_workspace") == "canvas":
        # §2 rule 6：無來源欄位的舊專案；明確 creation_source=studio 不得被覆蓋（r1 finding）
        return {"workspace": "canvas", "sid": None, "conv": None}
    # studio 與 unknown（§2 rule 7）：unknown 回 workspace="unknown"，前端顯示「選擇工作區」提示
    if src == "unknown":
        return {"workspace": "unknown", "sid": None, "conv": None}
    return {"workspace": "studio", "sid": None, "conv": None}


def _video_like(name: str, out: dict) -> bool:
    if str(out.get("type") or "") == "video":
        return True
    return str(name).lower().endswith((".mp4", ".webm", ".mov"))


def _audio_like(name: str, out: dict) -> bool:
    if str(out.get("type") or "") == "audio":
        return True
    return str(name).lower().endswith((".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus"))


def _cross_source_counts(plan: dict) -> tuple[int, int]:
    """跨來源去重計數（檔名去重，純讀）：頂層 shots＋workbench shots＋canvas nodes 輸出。"""
    images: set[str] = set()
    videos: set[str] = set()
    for s in plan.get("shots") or []:
        if s.get("image"):
            images.add(s["image"])
        if s.get("video"):
            videos.add(s["video"])
    for ss in _wb_sessions(plan).values():
        if not isinstance(ss, dict):
            continue
        for s in ss.get("shots") or []:
            if s.get("image"):
                images.add(s["image"])
            if s.get("video"):
                videos.add(s["video"])
    for n in (plan.get("canvas") or {}).get("nodes") or []:
        if not isinstance(n, dict):
            continue
        out = n.get("output") or {}
        f = str(out.get("file") or "")
        if not f or _audio_like(f, out):  # 音訊輸出不計入圖/片數（r1 finding）
            continue
        (videos if _video_like(f, out) else images).add(f)
    return len(images), len(videos)


def _summary_cover(plan: dict) -> tuple[str | None, str | None]:
    """封面優先序（§1）：Canvas 最新輸出 → 工作台分鏡圖 → 頂層 shot → cast sheet。

    「最新」以 node.ran.at 時間取（r1 finding：陣列順序不等于最新；缺 ran.at 時退回陣列順序）。
    回傳 (cover, cover_video)。只讀既有素材，不造假（R8）；音訊輸出不得選為封面。
    """
    def ran_at(n: dict) -> str:
        ran = n.get("ran") if isinstance(n.get("ran"), dict) else {}
        return str(ran.get("at") or "")

    img_nodes = []
    vid_nodes = []
    for n in (plan.get("canvas") or {}).get("nodes") or []:
        if not isinstance(n, dict):
            continue
        out = n.get("output") or {}
        f = str(out.get("file") or "")
        if not f or _audio_like(f, out):
            continue
        (vid_nodes if _video_like(f, out) else img_nodes).append(n)
    # ran.at 較新的節點優先；平手 → 取陣列順序較後者；缺 ran.at 視為最新並仍按陣列順序
    # （r2 finding：前節點有時間、後節點缺時間 → 後者依陣列順序勝出）
    MISSING_AT = "9999-12-31 23:59:59"
    def pick_latest(nodes):
        return max(range(len(nodes)), key=lambda i: (ran_at(nodes[i]) or MISSING_AT, i))
    cover = img_nodes[pick_latest(img_nodes)]["output"]["file"] if img_nodes else None
    cover_video = vid_nodes[pick_latest(vid_nodes)]["output"]["file"] if vid_nodes else None
    if cover is None or cover_video is None:
        _, latest = _latest_session(_wb_sessions(plan))
        for s in (latest or {}).get("shots") or []:
            if cover is None and s.get("image"):
                cover = s["image"]
            if cover_video is None and s.get("video"):
                cover_video = s["video"]
    if cover is None or cover_video is None:
        for s in plan.get("shots") or []:
            if cover is None and s.get("image"):
                cover = s["image"]
            if cover_video is None and s.get("video"):
                cover_video = s["video"]
    if cover is None:
        cover = next((c["sheet"] for c in plan.get("cast") or [] if c.get("sheet")), None)
    return cover, cover_video


def list_projects() -> list[dict]:
    out = []
    paths = sorted(PROJECTS.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in paths:
        try:
            plan = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        shots = plan.get("shots") or []
        # §1 統一鏡數：最新「含分鏡」的 workbench session 優先；否則頂層 shots
        shot_sessions = [s for s in _wb_sessions(plan).values()
                         if isinstance(s, dict) and s.get("shots")]
        latest = _latest_session({s.get("sid") or id(s): s for s in shot_sessions})[1]
        unified_shots = len((latest or {}).get("shots") or []) or len(shots)
        images, videos = _cross_source_counts(plan)
        cover, cover_video = _summary_cover(plan)
        route = _routing(plan)
        out.append(
            {
                "id": plan.get("id"),
                "title": plan.get("title"),
                "workspace_id": plan.get("workspace_id"),  # S2：列表過濾用（§3）
                "style": plan.get("style"),
                "ratio": plan.get("ratio"),
                "duration_seconds": plan.get("duration_seconds"),
                "created_at": plan.get("created_at"),
                "updated_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
                "creation_source": project_creation_source(plan),
                "visibility": project_visibility(plan),  # PUB-01：唯讀標示／匿名過濾用
                "canvas_has_content": canvas_has_content(plan),
                "shots": unified_shots,
                "wb": len(_wb_sessions(plan)),  # 正規化後計數（r2 finding：原始 sessions 可能非 dict）
                "images": images,
                "videos": videos,
                "cover": cover,
                "cover_video": cover_video,
                # START-01 P2-1：lifecycle 推導用布林值（摘要不帶 script/film 內容）
                "script_expanded": bool(plan.get("script")),
                "has_film": bool(plan.get("film")),
                # §3 後端 8：摘要附路由結果，前端免二次請求（決策表 §2，純讀）
                "workspace": route["workspace"],
                "restore_sid": route["sid"],
                "restore_conv": route["conv"],
            }
        )
    return out


def media_dir(pid: str) -> Path:
    d = MEDIA / _safe(pid)
    d.mkdir(parents=True, exist_ok=True)
    return d


@contextlib.contextmanager
def job_lock(jid: str) -> Iterator[None]:
    """job 檔寫入鎖（§4 worker 終態協定①；與 project_lock 同型，key 不同域）。"""
    if not re.fullmatch(r"[a-f0-9]{12}", jid or ""):
        raise ValueError("invalid job id")
    with _LOCKS_GUARD:
        lock = _LOCKS.setdefault(f"job:{jid}", threading.RLock())
    with lock, _file_lock("job", jid):
        yield


# job 生命週期（設計 §4）：queued/running 可推進；cancelling 僅能推進到 cancelled；
# cancelled/done/failed/succeeded/error 為終態——任何寫回一律丟棄（不覆寫取消／完成狀態；
# succeeded/error 補全為 s2a r1-omp P2：store 級 save_job 終態 re-check 之前漏此二值）。
JOB_TERMINAL_STATES = frozenset({"cancelled", "done", "failed", "succeeded", "error"})


def save_job(job: dict) -> dict:
    """§4 worker 終態協定的最後一道防線：鎖內重讀 job 檔再原子寫。

    - 鎖內重讀後，現狀態已終態（cancelled/done/failed）→ 丟棄本次寫回（設計 §4③：
      不覆寫取消狀態）；回傳磁碟上的現行 job，caller 應以其為權威狀態。
    - 現狀態 cancelling → 僅允許寫入 cancelled（取消流程推進），其餘丟棄。
    - 檔案不存在 → 視為首次受理建立，照寫；hard delete 後的「不重建」由呼叫端在
      save_job 前自行重讀守衛（設計 §4）。
    """
    jid = str(job.get("id") or "")
    if not re.fullmatch(r"[a-f0-9]{12}", jid):
        raise ValueError("invalid job id")
    path = JOBS / f"{jid}.json"
    with job_lock(jid):
        if path.is_file():
            try:
                current = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                current = None
            state = (current or {}).get("state")
            if state in JOB_TERMINAL_STATES or (state == "cancelling" and job.get("state") != "cancelled"):
                return current or job  # 丟棄結果、不寫回
        _atomic_write(path, job)
    return job


def load_job(jid: str) -> dict:
    if not re.fullmatch(r"[a-f0-9]{12}", jid or ""):
        raise ValueError("invalid job id")
    path = JOBS / f"{jid}.json"
    if not path.is_file():
        raise FileNotFoundError(jid)
    return json.loads(path.read_text(encoding="utf-8"))


def list_jobs(predicate: Callable[[dict], bool] | None = None, limit: int | None = 30) -> list[dict]:
    """列出 job 檔（mtime 新→舊）。設計 §3：**先過濾可見性（predicate）、後排序與截斷**
    ——不得先取全系統前 N 筆再過濾，否則他人新增會擠掉本人清單。

    - ``predicate``：可見性鉤子，收 job dict、回傳是否可見（例：app 端以專案現值
      解析 workspace 後判斷）。None = 不過濾。
    - ``limit``：過濾後截斷筆數；``None`` = 不截斷（START-01 S2/R1：lifecycle 推導需
      全量 script job，否則較舊專案會被擠出誤判）。
    """
    out: list[dict] = []
    for path in sorted(JOBS.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            job = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if predicate is not None and not predicate(job):
            continue
        out.append(job)
        if limit is not None and len(out) >= limit:
            break
    return out
