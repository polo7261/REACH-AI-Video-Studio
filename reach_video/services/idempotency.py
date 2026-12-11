"""冪等紀錄（§6.1 建立前原子搶佔）。

M1 以 `data/idempotency/<sha256>.json` 為唯一事實來源：O_EXCL 原子搶佔、同鍵同內容回
第一次結果、同鍵不同內容 409、pending 逾時（崩潰）接手重做。PG `idempotency_keys` 表
已於 005_director.sql 建立，M2 接上 Token principal 後再以 PG 為權威（現階段 file store
已滿足「並發只建一個」等驗收）。
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

from reach_video.config import DATA

try:
    import fcntl as _fcntl
except ImportError:  # pragma: no cover
    _fcntl = None

IDEM_ROOT = DATA / "idempotency"
TTL_SECONDS = 86400  # 24h（§6.1 expires_at）

# claim() 回傳狀態
CLAIMED = "claimed"      # 本次搶佔成功，可繼續
DONE = "done"            # 已存在且完成 → 回 result_ref
CONFLICT = "conflict"    # 同鍵不同內容 → 409
IN_PROGRESS = "in_progress"  # pending 未逾時 → 409 可重試
TAKEOVER = "takeover"    # pending 已逾時（崩潰）→ 以同一組 reserved_ids 重做


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _now_ts() -> float:
    return time.time()


def _parse_iso(value) -> float:
    """START-01 F1（R1）：ISO 時間字串 → epoch 秒；無效一律視為「已逾時」（0）。"""
    try:
        return datetime.fromisoformat(str(value)).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _path(principal: str, operation: str, key: str) -> Path:
    h = hashlib.sha256(f"{principal}\x00{operation}\x00{key}".encode()).hexdigest()
    return IDEM_ROOT / f"{h}.json"


def _atomic_write(path: Path, obj: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


@contextlib.contextmanager
def _lock(path: Path) -> Iterator[None]:
    """flock 序列化 takeover 的「重讀＋接手」；無 fcntl 時退回無鎖（dev 單程序）。"""
    if _fcntl is None:
        yield
        return
    lockpath = path.with_suffix(path.suffix + ".lock")
    fd = os.open(lockpath, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        _fcntl.flock(fd, _fcntl.LOCK_EX)
        yield
    finally:
        _fcntl.flock(fd, _fcntl.LOCK_UN)
        os.close(fd)


def _read(path: Path) -> Optional[dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def claim(principal: str, operation: str, key: str, request_sha256: str,
          reserved_ids: dict, pending_timeout: float | None = None) -> tuple[str, Optional[dict]]:
    """原子搶佔冪等紀錄。回傳 (status, record)。

    以「先寫完整內容到 temp → os.link」達成原子搶佔：link 在目標已存在時 FileExistsError，
    且內容已完整，避免並發讀者看到 O_EXCL 空檔／半寫入而誤判為損毀並重複搶佔。

    START-01 F1（R1）：``pending_timeout``（秒）給定時，pending 的存活判定改用
    ``updated_at`` 年齡（短時限接手，供「建立專案」等快操作使用；預設 None 維持
    既有 24h TTL 語意，不影響 M1 Director 等既有呼叫端）。
    """
    path = _path(principal, operation, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    rec = {
        "principal": principal, "operation": operation, "idempotency_key": key,
        "request_sha256": request_sha256, "state": "pending",
        "reserved_ids": reserved_ids, "result_ref": None,
        "expires_at": _now_ts() + TTL_SECONDS, "updated_at": _now_iso(),
    }
    tmp = path.with_suffix(path.suffix + f".tmp-{os.getpid()}-{int(time.time()*1e6)}")
    tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.link(tmp, path)  # 原子：path 已存在 → FileExistsError
    except FileExistsError:
        tmp.unlink(missing_ok=True)
        existing = _read(path)
        if existing is None:  # 不應發生（link 原子）；保守視為 in_progress
            return IN_PROGRESS, None
        if existing.get("request_sha256") != request_sha256:
            return CONFLICT, existing
        if existing.get("state") == "done":
            return DONE, existing
        # failed 或 pending：需在 flock 內重讀再判定（避免兩個併發重試都接手重做）
        with _lock(path):
            fresh = _read(path) or existing
            if fresh.get("request_sha256") != request_sha256:
                return CONFLICT, fresh
            if fresh.get("state") == "done":
                return DONE, fresh
            if fresh.get("state") == "pending" and _pending_fresh(fresh, pending_timeout):
                return IN_PROGRESS, fresh
            # failed，或 pending 已逾時 → 接手：轉 pending、刷新 expires_at（只有一個執行緒成功）
            fresh["state"] = "pending"
            fresh["expires_at"] = _now_ts() + TTL_SECONDS
            fresh["updated_at"] = _now_iso()
            _atomic_write(path, fresh)
            return TAKEOVER, fresh
    else:
        tmp.unlink(missing_ok=True)
        return CLAIMED, rec


def _pending_fresh(rec: dict, pending_timeout: float | None) -> bool:
    """pending 是否仍在進行中：pending_timeout 給定 → updated_at 年齡 < timeout；
    否則沿用既有語意 expires_at（claim 時 + TTL）未到。"""
    if pending_timeout is None:
        return float(rec.get("expires_at") or 0) > _now_ts()
    return (_now_ts() - _parse_iso(rec.get("updated_at"))) < pending_timeout


def complete(principal: str, operation: str, key: str, result_ref: dict) -> None:
    path = _path(principal, operation, key)
    with _lock(path):
        rec = _read(path)
        if rec is None:
            return
        rec["state"] = "done"
        rec["result_ref"] = result_ref
        rec["updated_at"] = _now_iso()
        _atomic_write(path, rec)


def fail(principal: str, operation: str, key: str) -> None:
    path = _path(principal, operation, key)
    with _lock(path):
        rec = _read(path)
        if rec is None:
            return
        rec["state"] = "failed"
        rec["updated_at"] = _now_iso()
        _atomic_write(path, rec)
