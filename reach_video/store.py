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
from typing import Any, Iterator

from .config import JOBS, MEDIA, PROJECTS


def _safe(pid: str) -> str:
    if not re.fullmatch(r"[a-f0-9]{10}", pid or ""):
        raise ValueError("invalid project id")
    return pid


def _atomic_write(path: Path, obj: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


# per-project 寫入鎖：讓「rev 檢查 → mutate → save」落在同一原子操作範圍。
# 用 RLock（可重入），load_project 的惰性遷移與 caller 的顯式持鎖可安全疊加。
_LOCKS: dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()


@contextlib.contextmanager
def project_lock(pid: str) -> Iterator[None]:
    pid = _safe(pid)
    with _LOCKS_GUARD:
        lock = _LOCKS.setdefault(pid, threading.RLock())
    with lock:
        yield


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


def save_project(plan: dict) -> dict:
    pid = _safe(plan["id"])
    plan["rev"] = int(plan.get("rev") or 0) + 1
    _atomic_write(PROJECTS / f"{pid}.json", plan)
    return plan


def load_project(pid: str) -> dict:
    path = PROJECTS / f"{_safe(pid)}.json"
    if not path.is_file():
        raise FileNotFoundError(pid)
    plan = json.loads(path.read_text(encoding="utf-8"))
    if _migrate_plan(plan):
        # 需要遷移：在寫入鎖內重新讀取再遷移，避免並發遷移互相覆寫、shot_id 漂移。
        with project_lock(plan.get("id") or pid):
            fresh = json.loads(path.read_text(encoding="utf-8"))
            if _migrate_plan(fresh):
                _atomic_write(path, fresh)
            return fresh
    return plan


CREATION_SOURCES = ("studio", "workbench", "director", "canvas")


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
    sessions = list(((plan.get("workbench") or {}).get("sessions") or {}).values())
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


def list_projects() -> list[dict]:
    out = []
    paths = sorted(PROJECTS.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in paths:
        try:
            plan = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        shots = plan.get("shots") or []
        cover = next((s["image"] for s in shots if s.get("image")), None) \
            or next((c["sheet"] for c in plan.get("cast") or [] if c.get("sheet")), None)
        out.append(
            {
                "id": plan.get("id"),
                "title": plan.get("title"),
                "style": plan.get("style"),
                "ratio": plan.get("ratio"),
                "duration_seconds": plan.get("duration_seconds"),
                "created_at": plan.get("created_at"),
                "updated_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
                "creation_source": project_creation_source(plan),
                "canvas_has_content": canvas_has_content(plan),
                "shots": len(shots),
                "wb": len(((plan.get("workbench") or {}).get("sessions")) or {}),
                "images": sum(1 for s in shots if s.get("image")),
                "videos": sum(1 for s in shots if s.get("video")),
                "cover": cover,
                "cover_video": next((s["video"] for s in shots if s.get("video")), None),
            }
        )
    return out


def media_dir(pid: str) -> Path:
    d = MEDIA / _safe(pid)
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_job(job: dict) -> dict:
    _atomic_write(JOBS / f"{job['id']}.json", job)
    return job


def load_job(jid: str) -> dict:
    if not re.fullmatch(r"[a-f0-9]{12}", jid or ""):
        raise ValueError("invalid job id")
    path = JOBS / f"{jid}.json"
    if not path.is_file():
        raise FileNotFoundError(jid)
    return json.loads(path.read_text(encoding="utf-8"))


def list_jobs() -> list[dict]:
    out = []
    for path in sorted(JOBS.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:30]:
        try:
            out.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return out
