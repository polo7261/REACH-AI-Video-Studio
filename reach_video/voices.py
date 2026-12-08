"""聲音：MiniMax 內建音色目錄、聲音克隆、專案角色聲音表。"""

from __future__ import annotations

import json
import os
import re
import threading
import time

import requests

from .config import DATA, PROVIDERS, key_for

# 取不到 /get_voice 時的備用清單（MiniMax 常用系統音色）
FALLBACK = [
    ("male-qn-qingse", "青澀青年"), ("male-qn-jingying", "精英青年"), ("male-qn-badao", "霸道青年"),
    ("male-qn-daxuesheng", "青年大學生"), ("female-shaonv", "少女"), ("female-yujie", "御姐"),
    ("female-chengshu", "成熟女性"), ("female-tianmei", "甜美女性"), ("presenter_male", "男性主持人"),
    ("presenter_female", "女性主持人"), ("audiobook_male_1", "男性有聲書 1"), ("audiobook_male_2", "男性有聲書 2"),
    ("audiobook_female_1", "女性有聲書 1"), ("audiobook_female_2", "女性有聲書 2"),
    ("clever_boy", "聰明男童"), ("cute_boy", "可愛男童"), ("lovely_girl", "萌萌女童"), ("cartoon_pig", "卡通豬小琪"),
]
EMOTIONS = ["", "neutral", "happy", "sad", "angry", "fearful", "disgusted", "surprised"]
_CACHE: dict = {"at": 0.0, "data": None}
VOICE_ID = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{7,255}$")


class VoiceError(RuntimeError):
    """MiniMax 聲音 API 錯誤；code／meta 供 M4 額度分類（quota.classify）使用。"""

    def __init__(self, message: str, code=None, meta: dict | None = None):
        super().__init__(message)
        self.code = code
        self.meta = meta or {}


def _base() -> str:
    return PROVIDERS["minimax"]["base_url"].rstrip("/")


def _auth() -> dict:
    key = key_for("minimax")
    if not key:
        raise VoiceError("MiniMax API key 未設定")
    return {"Authorization": f"Bearer {key}"}


def _ok(body: dict) -> dict:
    base = body.get("base_resp") or {}
    code = base.get("status_code")
    if code not in (0, None):
        raise VoiceError(f"{base.get('status_msg') or '失敗'}（{code}）", code,
                         {"status_code": code, "status_msg": base.get("status_msg") or ""})
    return body


def _record_quota(exc: Exception, model: str) -> None:
    """M4：克隆失敗若屬額度／未開通 → 回寫 model_status（voices 無 provider 參數，固定記 MiniMax）。"""
    from . import quota
    from .config import mark_model

    kind = quota.classify(exc)
    if kind in (quota.QUOTA_EXHAUSTED, quota.NOT_PROVISIONED):
        mark_model("minimax", model, "quota", note=quota.user_message(kind, "minimax", model)[:100],
                   kind=kind, raw=str(exc)[:120])


def catalog(refresh: bool = False) -> dict:
    """{builtin:[{id,name,desc}], cloned:[{id,name,desc}], source:'api'|'fallback'}"""
    if not refresh and _CACHE["data"] and time.time() - _CACHE["at"] < 3600:
        return _CACHE["data"]
    data = {"builtin": [{"id": i, "name": n, "desc": ""} for i, n in FALLBACK], "cloned": [], "source": "fallback"}
    try:
        r = requests.post(_base() + "/get_voice", headers=_auth() | {"Content-Type": "application/json"},
                          json={"voice_type": "all"}, timeout=20)
        body = _ok(r.json())
        sys_v = body.get("system_voice") or []
        if sys_v:
            data["builtin"] = [{"id": v.get("voice_id"), "name": v.get("voice_name") or v.get("voice_id"),
                                "desc": "、".join(v.get("description") or []) if isinstance(v.get("description"), list)
                                else str(v.get("description") or "")} for v in sys_v if v.get("voice_id")]
        data["cloned"] = [{"id": v.get("voice_id"), "name": v.get("voice_id"),
                           "desc": "、".join(v.get("description") or []) if isinstance(v.get("description"), list)
                           else str(v.get("description") or "")}
                          for v in (body.get("voice_cloning") or []) + (body.get("voice_generation") or []) if v.get("voice_id")]
        data["source"] = "api"
    except (requests.RequestException, ValueError, VoiceError) as exc:
        data["error"] = str(exc)[:200]
    # D29 §6.1：cloned 條目附上本地索引的 created_by（未記錄 → None；呼叫端 fail-closed 過濾）
    idx = _clone_index()
    data["cloned"] = [{**v, "created_by": (idx.get(str(v.get("id"))) or {}).get("created_by")}
                      for v in data.get("cloned") or []]
    _CACHE.update(at=time.time(), data=data)
    return data


_CLONE_LOCK = threading.Lock()


def _clone_index() -> dict[str, dict]:
    """D29：voice_clones.json 本地索引——``{voice_id: {created_by, created_at}}``（設計
    §2.3，只記 created_by、不記 workspace_id）。相容讀取舊 list 格式並正規化為 dict。
    """
    path = DATA / "voice_clones.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if isinstance(raw, dict):
        return {str(k): v for k, v in raw.items() if isinstance(v, dict)}
    if isinstance(raw, list):  # 舊格式：[{voice_id, created_by, created_at}, ...]
        return {str(x.get("voice_id")): {"created_by": x.get("created_by"),
                                         "created_at": x.get("created_at")}
                for x in raw if isinstance(x, dict) and x.get("voice_id")}
    return {}


def _clone_index_add(voice_id: str, created_by: int | None) -> None:
    path = DATA / "voice_clones.json"
    with _CLONE_LOCK:  # 併發 clone 不得互相覆寫索引
        idx = _clone_index()
        idx[str(voice_id)] = {"created_by": created_by,
                              "created_at": time.strftime("%Y-%m-%d %H:%M:%S")}
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)


def clone_owned_by(voice_id: str, user_id: int) -> bool:
    """D29：v1 克隆音色僅建立者本人可用（設計 §6.1）。本地索引無紀錄 → False（fail-closed）。"""
    entry = _clone_index().get(str(voice_id or ""))
    return entry is not None and entry.get("created_by") == user_id


def is_clone(voice_id: str) -> bool:
    """D29 判定強化：本地索引**或** MiniMax 目錄的 cloned 清單（catalog，含 1h 快取）皆視
    為克隆——索引漏記（遷移前克隆、索引遺失）不得當 builtin 放行（fail-closed，§6.1）。
    """
    vid = str(voice_id or "")
    if vid in _clone_index():
        return True
    try:
        cat = catalog()
    except Exception:  # noqa: BLE001 — 目錄取得失敗 → 僅以本地索引判定
        return False
    return any(str(v.get("id") or "") == vid for v in cat.get("cloned") or [])


def clone(data: bytes, filename: str, voice_id: str, preview_text: str = "", model: str = "speech-2.5-hd-preview", created_by: int | None = None) -> dict:
    """上傳音檔 → 建立克隆音色。MiniMax：音檔 10 秒～5 分鐘、mp3/m4a/wav；首次使用該音色時計費。"""
    # M4 預授權（裁決 Q6）：voice_clone 計 audio 額度（M4_PREAUTH_SPEC §1.4）
    from .services import preauth as _preauth
    try:
        _preauth.preauth_gate("audio", "minimax", model, node_kind="voice_clone")
    except _preauth.PreauthDenied as exc:
        raise VoiceError(str(exc), code="preauth_required") from exc
    if not VOICE_ID.fullmatch(voice_id or ""):
        raise VoiceError("音色 ID 需英文字母開頭、至少 8 碼，只能含英數、- 或 _")
    try:
        up = requests.post(_base() + "/files/upload", headers=_auth(), data={"purpose": "voice_clone"},
                           files={"file": (filename, data)}, timeout=120)
        body = _ok(up.json())
        fid = (body.get("file") or {}).get("file_id")
        if not fid:
            raise VoiceError(f"上傳失敗：{str(body)[:160]}")
        payload = {"file_id": fid, "voice_id": voice_id, "need_noise_reduction": True, "need_volume_normalization": True}
        if preview_text:
            payload |= {"text": preview_text[:300], "model": model}
        r = requests.post(_base() + "/voice_clone", headers=_auth() | {"Content-Type": "application/json"},
                          json=payload, timeout=180)
        res = _ok(r.json())
    except requests.RequestException as exc:
        raise VoiceError(f"連線失敗：{exc.__class__.__name__}") from exc
    except ValueError as exc:
        raise VoiceError("回應不是 JSON") from exc
    except VoiceError as exc:
        _record_quota(exc, model)  # M4：額度不足 → 記 model_status，讓 Model Center 顯示
        raise
    _CACHE["at"] = 0  # 讓目錄重新整理
    _clone_index_add(voice_id, created_by)  # D29：只記 created_by
    return {"voice_id": voice_id, "demo_audio": res.get("demo_audio") or "", "input_sensitive": res.get("input_sensitive")}


# ---------------------------------------------------------------- 專案角色聲音表
DEFAULT_ROLE = {"voice_id": "male-qn-qingse", "speed": 1.0, "pitch": 0, "vol": 1.0, "emotion": "", "locked": False}


def clean_role(r: dict) -> dict | None:
    rid = re.sub(r"[^\w-]", "", str(r.get("id") or ""))[:40]
    if not rid:
        return None

    def num(k, lo, hi, d):
        try:
            return max(lo, min(hi, float(r.get(k, d))))
        except (TypeError, ValueError):
            return d
    vid = str(r.get("voice_id") or DEFAULT_ROLE["voice_id"])[:120]
    return {"id": rid, "name": str(r.get("name") or rid)[:40], "desc": str(r.get("desc") or "")[:200],
            "voice_id": vid, "speed": num("speed", 0.5, 2.0, 1.0), "pitch": int(num("pitch", -12, 12, 0)),
            "vol": num("vol", 0.1, 3.0, 1.0),
            "emotion": r.get("emotion") if r.get("emotion") in EMOTIONS else "",
            "locked": bool(r.get("locked")), "reason": str(r.get("reason") or "")[:200]}


def roles(plan: dict) -> list[dict]:
    cast = (plan.get("voices") or {}).get("roles")
    if cast:
        return cast
    return [clean_role({"id": "narrator", "name": "旁白", "desc": "畫外音／口白", "voice_id": "presenter_male"})]


def role_map(plan: dict) -> dict:
    return {r["id"]: r for r in roles(plan)}
