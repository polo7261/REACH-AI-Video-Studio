"""地端 Tela 引擎 Provider（sfumato-ai/tela 原生 `tela serve`，OpenAI 相容 /v1/* API）。

與 ComfyUI（comfyui.py）**完全分開**：不同 kind（local-tela vs comfyui）、不同 base_env
（TELA_BASE_URL vs COMFYUI_*）、不同協定。不經過 Tela Studio WebUI——Studio 是給人用的
介面（佇列面板／作品庫），REACH 直接打引擎原生端點，KV cache 常駐、重複生成更快。

原生協定（docs: skills/tela/tasks/serve.md）：
  POST /v1/videos            非同步送件（202 → {"id":"vid_..."}）
  GET  /v1/videos/{id}       輪詢（queued|in_progress|completed|failed, progress 0..100）
  GET  /v1/videos/{id}/content  下載完成 mp4
  POST /v1/images/generations 同步生圖（response_format=b64_json）
  GET  /health /v1/models    健康與已裝 checkpoint

refs／first_frame 直接吃 data URI（免上傳步驟）。模型由 serve 啟動 --checkpoint 決定，
此處依種類自 /v1/models 挑語義相符的 checkpoint（image→含 "image"、video→含 "fl2va"/"ref2va"），
無匹配就不帶 model（用啟動預設）。金鑰 TELA_API_KEY 為選用；**設了之後 /content 下載也要帶**，
而 REACH 的 job 下載走無鑰 requests——要設金鑰的話需一併調整 providers.download。
"""

from __future__ import annotations

import base64

import requests

from .config import PROVIDERS, env

DEFAULT_PROVIDER = "local-tela"

# 影片：REACH 解析度 → 官方 MP 格線（與 Tela Studio VIDEO_SIZE_MAP 同表：0.98MP/16:9＝1312x736）
_MP_BY_RESOLUTION = {"480P": "0.4", "540P": "0.5", "720P": "0.7", "768P": "0.98",
                     "1080P": "2.0", "1440P": "2.0", "2160P": "2.0"}
_VIDEO_SIZES = {
    "0.4": {"16:9": "832x480", "9:16": "480x832", "4:3": "736x544", "3:4": "544x736", "1:1": "640x640"},
    "0.5": {"16:9": "928x544", "9:16": "544x928", "4:3": "832x608", "3:4": "608x832", "1:1": "704x704"},
    "0.7": {"16:9": "1120x640", "9:16": "640x1120", "4:3": "960x736", "3:4": "736x960", "1:1": "832x832"},
    "0.98": {"16:9": "1312x736", "9:16": "736x1312", "4:3": "1152x864", "3:4": "864x1152", "1:1": "992x992"},
    "2.0": {"16:9": "1888x1056", "9:16": "1056x1888", "4:3": "1632x1216", "3:4": "1216x1632", "1:1": "1408x1408"},
}
_ASPECTS = {"16:9", "9:16", "1:1", "4:3", "3:4"}


class TelaError(RuntimeError):
    """tela serve 呼叫失敗（訊息含原始摘要）。"""


def _conf(provider_id: str) -> dict:
    p = PROVIDERS.get(provider_id) or {}
    if p.get("kind") != "local-tela":
        raise TelaError(f"{provider_id} 不是 Tela 端點（kind=local-tela）")
    return p


def base(provider_id: str = DEFAULT_PROVIDER) -> str:
    p = _conf(provider_id)
    return env(p["base_env"], p.get("base_url") or "").rstrip("/")


def _headers(provider_id: str = DEFAULT_PROVIDER, json_body: bool = False) -> dict:
    key = env(_conf(provider_id).get("key_env", ""))
    h = {"Authorization": f"Bearer {key}"} if key else {}
    if json_body:
        h["Content-Type"] = "application/json"
    return h


def _req(method: str, path: str, provider_id: str = DEFAULT_PROVIDER, timeout: int = 30, **kw) -> requests.Response:
    try:
        r = requests.request(method, base(provider_id) + path, headers=_headers(provider_id),
                             timeout=timeout, **kw)
    except requests.RequestException as exc:
        raise TelaError(f"連線失敗：{exc.__class__.__name__}（{base(provider_id)}；tela serve 有在跑嗎？）") from exc
    if r.status_code >= 400:
        try:
            err = r.json().get("error") or {}
            detail = str(err.get("message") or err)[:160] if isinstance(err, dict) else str(err)[:160]
        except ValueError:
            detail = r.text[:160]
        raise TelaError(f"HTTP {r.status_code} {detail}".strip())
    return r


def frames_from_seconds(sec: float) -> int:
    """秒數 @24fps 貼合 MiniMax-H3 的 17k+5 幀網格（5s→124＝5.17s，與引擎實測一致）。"""
    s = max(0.5, float(sec))
    k = max(1, int(round((s * 24.0 - 5.0) / 17.0)))
    return 17 * k + 5


def _pick_model(kind: str, provider_id: str) -> str:
    """從 /v1/models 挑 checkpoint：image→含 image；video→含 fl2va/ref2va。無匹配 → 空字串。"""
    try:
        body = _req("GET", "/v1/models", provider_id, timeout=10).json()
    except TelaError:
        return ""
    items = body.get("data") or body.get("models") or []
    ids = [str(m.get("id") or "") for m in items if isinstance(m, dict) and m.get("id")]
    for key in (("image",) if kind == "image" else ("fl2va", "ref2va")):
        for mid in ids:
            if key in mid.lower():
                return mid
    return ""


# ---------------------------------------------------------------- 影片（非同步）
def video_create(model: str, prompt: str, duration: float = 5, resolution: str = "768P",
                 ratio: str = "16:9", first_frame_data_uri: str | None = None,
                 negative: str = "", generate_audio: bool = True, steps: int | None = None,
                 provider_id: str = DEFAULT_PROVIDER) -> dict:
    """送出影片任務；回 {"task_id": "vid_..."}（後續 poll/video content 同 id）。"""
    mp = _MP_BY_RESOLUTION.get(str(resolution).upper(), "0.98")
    grid = _VIDEO_SIZES[mp]
    payload: dict = {
        "prompt": (prompt or "").strip(),
        "frames": frames_from_seconds(duration),
        "size": grid.get(ratio) or grid["16:9"],
        "audio": "generate" if generate_audio else "none",
        "seed": -1,
    }
    if steps:
        payload["steps"] = int(steps)
    if first_frame_data_uri:
        payload["first_frame"] = first_frame_data_uri  # serve 原生吃 data URI
    picked = _pick_model("video", provider_id)
    if picked:
        payload["model"] = picked
    body = _req("POST", "/v1/videos", provider_id, timeout=60, json=payload).json()
    tid = str(body.get("id") or "")
    if not tid:
        raise TelaError(f"送件失敗：{str(body)[:160]}")
    return {"task_id": tid}


def poll(task_id: str, provider_id: str = DEFAULT_PROVIDER) -> dict:
    """回 {state: queued|running|succeeded|failed, url?, message?}；url 為 /content 絕對 URL。"""
    body = _req("GET", f"/v1/videos/{task_id}", provider_id).json()
    status = str(body.get("status") or "").strip().lower()
    if status == "completed":
        return {"state": "succeeded", "url": f"{base(provider_id)}/v1/videos/{task_id}/content", "raw": body}
    if status in ("failed", "cancelled", "canceled"):
        err = body.get("error")
        msg = err.get("message") if isinstance(err, dict) else err
        return {"state": "failed", "message": str(msg or status)[:200], "raw": body}
    if status in ("in_progress", "running"):
        return {"state": "running", "raw": body}
    return {"state": "queued", "raw": body}  # queued／未知狀態一律視為排隊（保守）


def health(provider_id: str = DEFAULT_PROVIDER) -> dict:
    """輕量探測：/health（ok/ready/GPU/VRAM/queue），不觸發生成。"""
    body = _req("GET", "/health", provider_id, timeout=8).json()
    gpu = body.get("gpu") or {}
    gpu_name = gpu.get("name") if isinstance(gpu, dict) else str(gpu or "")
    return {
        "ok": bool(body.get("ok", True)),
        "ready": bool(body.get("ready", True)),
        "gpu": str(gpu_name or "?"),
        "vram_free_gb": float(gpu.get("vram_free_gb") or 0) if isinstance(gpu, dict) else 0.0,
        "vram_total_gb": float(gpu.get("vram_total_gb") or 0) if isinstance(gpu, dict) else 0.0,
        "queue": int(body.get("queue") or 0) if not isinstance(body.get("queue"), dict) else int(
            (body.get("queue") or {}).get("pending") or 0),
    }


# ---------------------------------------------------------------- 生圖（同步）
def run_image(model: str, prompt: str, size: str = "1280x720", references: list[str] | None = None,
              negative: str = "", provider_id: str = DEFAULT_PROVIDER, timeout: int = 900) -> dict:
    """同步生圖：POST /v1/images/generations（b64_json）；回 {b64, url?, raw}。"""
    payload: dict = {
        "prompt": (prompt or "").strip(),
        "size": str(size) if "x" in str(size) else "1312x736",
        "response_format": "b64_json",
        "seed": -1,
    }
    if references:
        payload["refs"] = [r for r in references[:9] if r]  # serve 原生吃 data URI
    picked = _pick_model("image", provider_id)
    if picked:
        payload["model"] = picked
    body = _req("POST", "/v1/images/generations", provider_id, timeout=timeout, json=payload).json()
    items = body.get("data") or []
    item = items[0] if isinstance(items, list) and items else {}
    b64 = item.get("b64_json") or item.get("b64") or body.get("b64")
    if b64:
        return {"b64": str(b64), "url": item.get("url") or "", "raw": body}
    url = item.get("url") or body.get("url")
    if url:
        data = _req("GET", url.removeprefix(base(provider_id)), provider_id, timeout=300).content
        return {"b64": base64.b64encode(data).decode(), "url": url, "raw": body}
    raise TelaError(f"生圖回應格式未知：{str(body)[:160]}")
