"""地端 ComfyUI Provider（多端點：local-comfy＝Colab 隧道／地端、local-comfy-240＝192.168.0.240:8188）。

流程：workflows/comfyui/<id>.json（API 格式 + 佔位符）→ POST /prompt → 輪詢 /history → /view 取檔。
佔位符：整個字串為 "{{name}}" 時替換成對應型別的值；常用 prompt / negative / seed /
width / height / frames / fps / image。用 scripts/comfy_import.py 由 ComfyUI「Export (API)」自動產生。

所有函式可帶 provider_id 指定端點（預設 "local-comfy"，維持舊有呼叫相容）；
網址與金鑰依 reach_video.config.PROVIDERS[provider_id] 的 base_env／key_env 取值。
"""

from __future__ import annotations

import base64
import json
import random
import re
import time
import uuid
from pathlib import Path
from urllib.parse import urlencode

import requests

from .config import PROVIDERS, ROOT, WORKFLOWS_DIR, env

WORKFLOW_DIR = WORKFLOWS_DIR / "comfyui"
CLIENT_ID = f"reach-{uuid.uuid4().hex[:8]}"
DEFAULT_PROVIDER = "local-comfy"
_FULL = re.compile(r"^\{\{(\w+)\}\}$")
_ANY = re.compile(r"\{\{(\w+)\}\}")
SHORT_SIDE = {"480": 480, "540": 544, "720": 720, "768": 768, "1080": 1088, "1440": 1440, "2160": 2160}
RATIOS = {"16:9": (16, 9), "9:16": (9, 16), "1:1": (1, 1), "4:3": (4, 3), "3:4": (3, 4), "21:9": (21, 9)}


class ComfyError(RuntimeError):
    pass


def _conf(provider_id: str) -> dict:
    p = PROVIDERS.get(provider_id) or {}
    if p.get("kind") != "comfyui":
        raise ComfyError(f"未知或非 ComfyUI 的 provider：{provider_id}")
    return p


def base(provider_id: str = DEFAULT_PROVIDER) -> str:
    p = _conf(provider_id)
    return env(p["base_env"], p.get("base_url") or "").rstrip("/")


def _headers(provider_id: str = DEFAULT_PROVIDER) -> dict:
    p = _conf(provider_id)
    key = env(p.get("key_env", ""))
    return {"Authorization": f"Bearer {key}"} if key else {}


# R2（P1b）：模組層旗標跨執行緒競態——改 contextvar（per-thread／per-task，天然隔離）。
# providers._comfy 進出時 set/reset；_req 需經 preauth 閘門（第二道，規格 §3.2）。
import contextvars as _cvars

_PREAUTH_REQUIRED: _cvars.ContextVar[bool] = _cvars.ContextVar("reach_comfy_preauth", default=False)


def _req(method: str, path: str, provider_id: str = DEFAULT_PROVIDER, **kw) -> requests.Response:
    if _PREAUTH_REQUIRED.get():
        from .services import preauth as _preauth  # 延遲載入避免循環
        try:
            _preauth.preauth_gate("free", provider_id, "", node_kind="comfyui")
        except _preauth.PreauthDenied as exc:
            raise ComfyError(str(exc)) from exc
    kw.setdefault("timeout", 30)
    url = base(provider_id) + path
    try:
        r = requests.request(method, url, headers=_headers(provider_id), **kw)
    except requests.RequestException as exc:
        raise ComfyError(f"連線 {url} 失敗：{exc.__class__.__name__}") from exc
    if r.status_code >= 400:
        raise ComfyError(f"HTTP {r.status_code}：{r.text[:300]}")
    return r


# ---------------------------------------------------------------- workflows
_INSTALLED: dict = {}  # provider_id -> {"at": float, "data": dict}（每個端點各自快取）


def installed_cached(ttl: int = 60, provider_id: str = DEFAULT_PROVIDER) -> dict:
    """已安裝模型快取（依端點分開）；連不到該 ComfyUI 時回空（內建預設就不顯示）。"""
    ent = _INSTALLED.setdefault(provider_id, {"at": 0.0, "data": {}})
    if time.time() - ent["at"] > ttl:
        try:
            ent["data"] = installed(provider_id)
        except ComfyError:
            ent["data"] = {}
        ent["at"] = time.time()
    return ent["data"]


def list_workflows(provider_id: str = DEFAULT_PROVIDER) -> list[dict]:
    from . import comfy_presets

    out = []
    custom = set()
    for f in sorted(WORKFLOW_DIR.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and isinstance(d.get("workflow"), dict):
            out.append({"id": d.get("id") or f.stem, "kind": d.get("kind", "image"),
                        "status": d.get("status", "untested"), "note": d.get("note", ""), "_file": f})
            custom.add(out[-1]["id"])
    for pid in comfy_presets.available(installed_cached(provider_id=provider_id)):
        if pid not in custom:  # 同名自訂 workflow 優先
            p = comfy_presets.PRESETS[pid]
            out.append({"id": pid, "kind": p["kind"], "status": "builtin", "note": p["note"], "_preset": pid})
    return out


def models_for_config(provider_id: str = DEFAULT_PROVIDER) -> list[dict]:
    return [{k: v for k, v in w.items() if not k.startswith("_")} for w in list_workflows(provider_id)]


def first(kind: str, provider_id: str = DEFAULT_PROVIDER) -> str | None:
    return next((w["id"] for w in list_workflows(provider_id) if w["kind"] == kind), None)


def default(kind: str, provider_id: str = DEFAULT_PROVIDER) -> str | None:
    """預設 workflow：先看 comfy_presets.DEFAULT_BY_KIND 釘選，缺件才退回第一個。"""
    from . import comfy_presets

    ids = [w["id"] for w in list_workflows(provider_id) if w["kind"] == kind]
    pin = comfy_presets.DEFAULT_BY_KIND.get(kind)
    if pin and pin in ids:
        return pin
    return ids[0] if ids else None


def load(wid: str, provider_id: str = DEFAULT_PROVIDER) -> dict:
    from . import comfy_presets

    for w in list_workflows(provider_id):
        if w["id"] == wid:
            if w.get("_preset"):
                return comfy_presets.spec(w["_preset"])
            return json.loads(w["_file"].read_text(encoding="utf-8"))
    raise ComfyError(f"找不到 workflow「{wid}」（放到 workflows/comfyui/）")


def fill(obj, values: dict):
    if isinstance(obj, dict):
        return {k: fill(v, values) for k, v in obj.items()}
    if isinstance(obj, list):
        return [fill(v, values) for v in obj]
    if isinstance(obj, str):
        m = _FULL.match(obj)
        if m and m.group(1) in values:
            return values[m.group(1)]
        return _ANY.sub(lambda mm: str(values.get(mm.group(1), mm.group(0))), obj)
    return obj


def _unresolved(obj) -> set[str]:
    s = json.dumps(obj, ensure_ascii=False)
    return set(_ANY.findall(s))


# ---------------------------------------------------------------- io
def upload_image(data_uri: str, provider_id: str = DEFAULT_PROVIDER) -> str:
    head, _, b64 = data_uri.partition(",")
    raw = base64.b64decode(b64 or head)
    ext = "jpg" if "jpeg" in head else "png"
    files = {"image": (f"reach-{uuid.uuid4().hex[:8]}.{ext}", raw, f"image/{'jpeg' if ext == 'jpg' else 'png'}")}
    body = _req("POST", "/upload/image", provider_id, files=files, data={"overwrite": "true"}, timeout=60).json()
    sub = body.get("subfolder") or ""
    return f"{sub}/{body['name']}" if sub else body["name"]


def submit(wid: str, values: dict, provider_id: str = DEFAULT_PROVIDER) -> str:
    spec = load(wid, provider_id)
    vals = dict(spec.get("defaults") or {})
    vals.update({k: v for k, v in values.items() if v not in (None, "")})
    if vals.get("seed") in (None, "", -1, "-1", "random"):
        vals["seed"] = random.randint(1, 2**48)
    graph = fill(spec["workflow"], vals)
    missing = _unresolved(graph)
    if missing:
        raise ComfyError(f"workflow「{wid}」缺少參數：{', '.join(sorted(missing))}")
    body = _req("POST", "/prompt", provider_id, json={"prompt": graph, "client_id": CLIENT_ID}, timeout=60).json()
    if body.get("node_errors"):
        raise ComfyError(f"workflow 驗證失敗：{json.dumps(body['node_errors'], ensure_ascii=False)[:300]}")
    pid = body.get("prompt_id")
    if not pid:
        raise ComfyError(f"無 prompt_id：{str(body)[:200]}")
    return pid


def _files(outputs: dict) -> list[dict]:
    files = []
    for node in outputs.values():
        for key in ("videos", "gifs", "video", "images", "audio"):
            for f in node.get(key) or []:
                if isinstance(f, dict) and f.get("filename") and f.get("type", "output") == "output":
                    files.append(f)
    return files


def view_url(f: dict, provider_id: str = DEFAULT_PROVIDER) -> str:
    q = urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""), "type": f.get("type", "output")})
    return f"{base(provider_id)}/view?{q}"


def poll(prompt_id: str, prefer: str = "", provider_id: str = DEFAULT_PROVIDER) -> dict:
    """回傳 {state: queued|running|succeeded|failed, url?, files?, message?}。"""
    hist = _req("GET", f"/history/{prompt_id}", provider_id).json().get(prompt_id)
    if not hist:
        q = _req("GET", "/queue", provider_id).json()
        running = any(item[1] == prompt_id for item in q.get("queue_running") or [])
        return {"state": "running" if running else "queued"}
    status = hist.get("status") or {}
    if status.get("status_str") == "error":
        msgs = [m[1] for m in status.get("messages") or [] if m and m[0] == "execution_error"]
        err = (msgs[0].get("exception_message") if msgs else "") or "執行錯誤"
        return {"state": "failed", "message": str(err)[:300]}
    if not status.get("completed", True):
        return {"state": "running"}
    files = _files(hist.get("outputs") or {})
    if not files:
        return {"state": "failed", "message": "執行完成但沒有輸出檔（確認有 Save 節點）"}
    exts = {"video": (".mp4", ".webm", ".mov", ".gif", ".webp"), "image": (".png", ".jpg", ".jpeg", ".webp")}.get(prefer, ())
    pick = next((f for f in files if f["filename"].lower().endswith(exts)), files[-1]) if exts else files[-1]
    return {"state": "succeeded", "url": view_url(pick, provider_id), "files": [view_url(f, provider_id) for f in files]}


def wait(prompt_id: str, prefer: str = "", timeout: int = 900, provider_id: str = DEFAULT_PROVIDER) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        st = poll(prompt_id, prefer, provider_id)
        if st["state"] in ("succeeded", "failed"):
            return st
        time.sleep(1.5)
    raise ComfyError(f"等待逾時（{timeout}s），prompt_id={prompt_id}")


# ---------------------------------------------------------------- high level
def _dims(spec: dict, width: int, height: int) -> tuple[int, int]:
    m = int((spec.get("defaults") or {}).get("size_multiple") or spec.get("size_multiple") or 16)
    return max(m, round(width / m) * m), max(m, round(height / m) * m)


def video_dims(resolution: str, ratio: str) -> tuple[int, int]:
    res = {"2K": "1440", "4K": "2160"}.get(str(resolution).upper(), resolution)
    short = SHORT_SIDE.get(re.sub(r"\D", "", res or "720") or "720", 720)
    a, b = RATIOS.get(ratio, (16, 9))
    return (round(short * a / b), short) if a >= b else (short, round(short * b / a))


def run_image(wid: str, prompt: str, size: str = "1024x1024", references: list[str] | None = None,
              negative: str = "", provider_id: str = DEFAULT_PROVIDER) -> dict:
    spec = load(wid, provider_id)
    try:
        w, h = (int(x) for x in size.lower().split("x"))
    except ValueError:
        w, h = 1024, 1024
    w, h = _dims(spec, w, h)
    vals = {"prompt": prompt, "negative": negative, "width": w, "height": h}
    if references and "image" in _unresolved(spec["workflow"]):
        vals["image"] = upload_image(references[0], provider_id)
    st = wait(submit(wid, vals, provider_id), "image", timeout=int(spec.get("timeout") or 600), provider_id=provider_id)
    if st["state"] != "succeeded":
        raise ComfyError(st.get("message") or "生成失敗")
    data = _req("GET", st["url"].replace(base(provider_id), ""), provider_id, timeout=120).content
    return {"b64": base64.b64encode(data).decode(), "url": st["url"], "raw": st}


def video_create(wid: str, prompt: str, duration: float = 5, resolution: str = "720P", ratio: str = "16:9",
                 first_frame_data_uri: str | None = None, negative: str = "",
                 provider_id: str = DEFAULT_PROVIDER) -> dict:
    spec = load(wid, provider_id)
    d = spec.get("defaults") or {}
    fps = d.get("fps") or 24
    frames = max(1, int(round(float(duration) * float(fps))))
    mult = int(spec.get("frame_multiple") or 0)
    if mult:
        frames = (frames // mult) * mult + 1
    w, h = _dims(spec, *video_dims(resolution, ratio))
    vals = {"prompt": prompt, "negative": negative, "width": w, "height": h, "frames": frames, "fps": fps}
    needs_image = "image" in _unresolved(spec["workflow"])
    if needs_image:
        if not first_frame_data_uri:
            raise ComfyError(f"workflow「{wid}」需要一張圖片（首幀或參考圖）")
        vals["image"] = upload_image(first_frame_data_uri, provider_id)
    return {"task_id": submit(wid, vals, provider_id), "frames": frames, "size": f"{w}x{h}"}


def health(provider_id: str = DEFAULT_PROVIDER) -> dict:
    s = _req("GET", "/system_stats", provider_id, timeout=8).json()
    dev = (s.get("devices") or [{}])[0]
    q = _req("GET", "/queue", provider_id, timeout=8).json()
    return {"version": (s.get("system") or {}).get("comfyui_version"), "gpu": dev.get("name"),
            "vram_free_gb": round((dev.get("vram_free") or 0) / 2**30, 1),
            "vram_total_gb": round((dev.get("vram_total") or 0) / 2**30, 1),
            "queue": len(q.get("queue_running") or []) + len(q.get("queue_pending") or []),
            "workflows": [w["id"] for w in list_workflows(provider_id)]}


FOLDERS = ("checkpoints", "diffusion_models", "unet", "text_encoders", "vae", "loras", "upscale_models", "clip_vision")


def installed(provider_id: str = DEFAULT_PROVIDER) -> dict:
    """ComfyUI 已安裝的模型檔（/models/<folder>）；打 provider_id 指定的端點。"""
    out = {}
    for folder in FOLDERS:
        try:
            items = _req("GET", f"/models/{folder}", provider_id, timeout=10).json()
        except ComfyError:
            continue
        if items:
            out[folder] = items
    return out
