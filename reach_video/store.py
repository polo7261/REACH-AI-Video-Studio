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

from .config import JOBS, MEDIA, PROJECTS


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
                "workspace_id": plan.get("workspace_id"),  # S2：列表過濾用（§3）
                "style": plan.get("style"),
                "ratio": plan.get("ratio"),
                "duration_seconds": plan.get("duration_seconds"),
                "created_at": plan.get("created_at"),
                "updated_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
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


@contextlib.contextmanager
def job_lock(jid: str) -> Iterator[None]:
    """job 檔寫入鎖（§4 worker 終態協定①；與 project_lock 同型，key 不同域）。"""
    if not re.fullmatch(r"[a-f0-9]{12}", jid or ""):
        raise ValueError("invalid job id")
    with _LOCKS_GUARD:
        lock = _LOCKS.setdefault(f"job:{jid}", threading.RLock())
    with lock:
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


def list_jobs(predicate: Callable[[dict], bool] | None = None, limit: int = 30) -> list[dict]:
    """列出 job 檔（mtime 新→舊）。設計 §3：**先過濾可見性（predicate）、後排序與截斷**
    ——不得先取全系統前 N 筆再過濾，否則他人新增會擠掉本人清單。

    - ``predicate``：可見性鉤子，收 job dict、回傳是否可見（例：app 端以專案現值
      解析 workspace 後判斷）。None = 不過濾。
    - ``limit``：過濾後截斷筆數。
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
        if len(out) >= limit:
            break
    return out
