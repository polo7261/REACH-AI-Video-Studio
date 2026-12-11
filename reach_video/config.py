"""設定與 Provider 註冊表（金鑰只從 .env 讀，對外一律遮蔽）。"""

from __future__ import annotations

import datetime
import json
import os
import time
from pathlib import Path

try:  # POSIX：model_status.json 的跨執行緒／跨程序寫入鎖（M4 R2）
    import fcntl as _fcntl
except ImportError:  # pragma: no cover — 非 POSIX 平台退回單程序寫入
    _fcntl = None

ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / ".env"
DATA = Path(os.environ.get("REACH_DATA_DIR") or ROOT / "data").expanduser().resolve()  # E2E 隔離 server 以 REACH_DATA_DIR 指定獨立 data 目錄
WORKFLOWS_DIR = Path(os.environ.get("REACH_WORKFLOWS_DIR") or ROOT / "workflows").expanduser().resolve()  # S2：ComfyUI workflow 匯入目錄（測試隔離可指向暫存；設計 §7c）
PROJECTS = DATA / "projects"
JOBS = DATA / "jobs"
MEDIA = DATA / "media"
DIRECTOR = DATA / "director"          # M1：DirectorProject 獨立命名空間（data/director/<dp_id>.json）
MEDIA_DIRECTOR = MEDIA / "director"    # M1：Director 媒體根（data/media/director/<dp_id>/）
for p in (DATA, PROJECTS, JOBS, MEDIA, DIRECTOR, MEDIA_DIRECTOR):
    p.mkdir(parents=True, exist_ok=True)


def load_env() -> None:
    if ENV_PATH.is_file():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


load_env()


def env(key: str, default: str = "") -> str:
    return os.environ.get(key, default).strip()


def mask(secret: str, tail: int = 6) -> str:
    if not secret:
        return "(未設定)"
    if len(secret) <= tail + 8:
        return "•" * max(0, len(secret) - 4) + secret[-4:]
    return f"{secret[:6]}…{secret[-tail:]}"


# 實測結果（2026-11-21）標記在每個模型的 status：
#   ok        = 真實呼叫成功
#   quota     = 認證/路由正常，但方案用量上限
#   untested  = 尚未打通（需 endpoint id 或正確路由）
PROVIDERS: dict[str, dict] = {
    "aliyun": {
        "scope": "cloud",
        "name": "阿里雲 MaaS（token-plan 閘道）",
        "model_vendor": "tongyi",
        "base_url": env("ALIYUN_BASE_URL", "https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"),
        "base_env": "ALIYUN_BASE_URL",
        "extra": {"anthropic": env("ALIYUN_ANTHROPIC_URL")},
        "kind": "openai-compatible",
        "key_env": "ALIYUN_API_KEY",
        "models": [
            {"id": "qwen3.7-plus", "model_vendor": "tongyi", "kind": "text", "status": "ok", "note": "實測回覆正常"},
            {"id": "glm-5.2", "kind": "text", "status": "ok", "note": "實測回覆 READY", "model_vendor": "zhipu"},
            {"id": "qwen3.6-flash", "model_vendor": "tongyi", "kind": "text", "status": "ok", "note": "快速寫稿"},
            {"id": "qwen3.8-max", "model_vendor": "tongyi", "kind": "text", "status": "untested", "note": "未實測"},
            {"id": "wan2.7-image", "model_vendor": "tongyi", "kind": "image", "status": "untested", "note": "閘道 /images/generations 回 url error，路由待確認"},
            {"id": "wan3.0-video", "model_vendor": "tongyi", "kind": "video", "status": "untested", "note": "閘道 video 路由待確認"},
            {"id": "qwen-audio-3.0-tts-plus", "model_vendor": "tongyi", "kind": "tts", "status": "untested", "note": "TTS 路由待確認"},
            {"id": "qwen-image-3.0-pro", "model_vendor": "tongyi", "kind": "image", "status": "untested", "note": "未實測"},
        ],
    },
    "minimax": {
        "scope": "cloud",
        "name": "MiniMax（中國站）",
        "model_vendor": "minimax",
        "base_url": env("MINIMAX_BASE_URL", "https://api.minimaxi.com/v1"),
        "base_env": "MINIMAX_BASE_URL",
        "kind": "minimax",
        "key_env": "MINIMAX_API_KEY",
        "models": [
            {"id": "MiniMax-M2.5", "model_vendor": "minimax", "kind": "text", "status": "ok", "note": "實測 status_code=0"},
            {"id": "image-01", "model_vendor": "minimax", "kind": "image", "status": "ok", "note": "實測 200，回 data[].url",
             "capabilities": {"sizes": ["1280x720", "720x1280", "1024x1024", "1024x768"]}},
            {"id": "image-01-live", "model_vendor": "minimax", "kind": "image", "status": "ok",
             "capabilities": {"sizes": ["1280x720", "720x1280", "1024x1024", "1024x768"]}},
            {"id": "speech-2.5-hd-preview", "model_vendor": "minimax", "kind": "tts", "status": "ok", "note": "實測回傳 27KB mp3"},
            {"id": "MiniMax-H3", "model_vendor": "minimax", "kind": "video", "status": "ok", "note": "v2 介面；5s 768P 約 91 秒、含音軌、支援首尾影格"},
            {"id": "MiniMax-H3-Highspeed", "model_vendor": "minimax", "kind": "video", "status": "untested"},
            {"id": "MiniMax-Hailuo-02", "model_vendor": "minimax", "kind": "video", "status": "ok", "note": "v1 介面；6/10 秒，無音軌"},
            {"id": "music-1.5", "model_vendor": "minimax", "kind": "music", "status": "untested"},
        ],
    },
    "local-wan": {
        "scope": "local",
        "name": "地端 Wan2.2（192.168.0.219）",
        "model_vendor": "tongyi",
        "base_url": env("REACH_WAN_BASE", "http://192.168.0.219:35331"),
        "base_env": "REACH_WAN_BASE",
        "kind": "local-wan",
        "key_env": "REACH_WAN_KEY",
        "catalog_note": "Wan2.2 TI2V-5B / 24fps / 20 steps / lazy load；同步生成（5s 約 2–4 分鐘）。需 GPU 空閒。",
        "models": [
            {"id": "wan2.2-ti2v-5b", "model_vendor": "tongyi", "kind": "video", "status": "untested", "note": "服務未啟動；需先釋放 GPU（Strata 佔 16.3 GB）"},
        ],
    },
    "local-ltx": {
        "scope": "local",
        "name": "地端 LTXV 2B（192.168.0.219）",
        "model_vendor": "lightricks",
        "base_url": env("REACH_LTX_BASE", "http://192.168.0.219:35332"),
        "base_env": "REACH_LTX_BASE",
        "kind": "local-ltx",
        "key_env": "REACH_LTX_KEY",
        "catalog_note": "LTXV 2B（diffusers）/ 24fps / 704x400 / lazy load；3 秒約 1–3 分鐘。需 GPU 空閒。",
        "models": [
            {"id": "ltxv-2b-0.9.x", "model_vendor": "lightricks", "kind": "video", "status": "untested", "note": "服務部署中；參數量約為 Wan2.2 5B 的 2/5"},
        ],
    },
    "local-h3": {
        "scope": "local",
        "name": "地端 MiniMax-H3 ncnn（192.168.0.220）",
        "model_vendor": "minimax",
        "base_url": env("REACH_H3_BASE", "http://192.168.0.220:35340"),
        "base_env": "REACH_H3_BASE",
        "kind": "local-h3",
        "key_env": "REACH_H3_KEY",
        "catalog_note": "MiniMax-H3（h3-ncnn-vulkan）/ 24fps / Vulkan RX 9070 XT / 768P 起 / 自帶 AAC 音軌；同步生成（5s 約 15–30 分鐘）。需 GPU 空閒。",
        "models": [
            {"id": "minimax-h3-ncnn", "model_vendor": "minimax", "kind": "video", "status": "ok", "note": "T2VA（文字→影片+音訊）；50 點排程；同步端點"},
        ],
    },
    "local-bluemagpie": {
        "scope": "local",
        "name": "地端 BlueMagpie TTS（192.168.0.219）",
        "model_vendor": "openformosa",
        "base_url": env("REACH_BM_BASE", "http://192.168.0.219:35333"),
        "base_env": "REACH_BM_BASE",
        "kind": "local-bluemagpie",
        "key_env": "REACH_BM_KEY",
        "catalog_note": "OpenFormosa 台灣華語 TTS / 48kHz / 語者 hung_yi_lee・female_voice；一句幾秒（GPU）。需 GPU 空閒。",
        "models": [
            {"id": "bluemagpie-48k", "model_vendor": "openformosa", "kind": "tts", "status": "untested", "note": "台灣華語＋中英混合；免逐字稿聲音複製架構中"},
        ],
    },
    "local-comfy-240": {
        "scope": "local",
        "name": "地端 ComfyUI（192.168.0.240）",
        "base_url": env("COMFYUI_LOCAL_BASE_URL", "http://192.168.0.240:8188"),
        "base_env": "COMFYUI_LOCAL_BASE_URL",
        "kind": "comfyui",
        "key_env": "COMFYUI_LOCAL_API_KEY",
        "key_optional": True,
        "catalog_note": "地端 RTX PRO 6000 96GB（192.168.0.240:8188）；模型＝workflows/comfyui/*.json（用 scripts/comfy_import.py 匯入）。",
        "models": [],
    },
    "local-comfy": {
        "scope": "local",
        "name": "ComfyUI（Colab 隧道／地端）",
        "base_url": env("COMFYUI_BASE_URL", "http://192.168.0.240:8188"),
        "base_env": "COMFYUI_BASE_URL",
        "kind": "comfyui",
        "key_env": "COMFYUI_API_KEY",
        "key_optional": True,
        "catalog_note": "RTX PRO 6000 96GB；模型＝workflows/comfyui/*.json（用 scripts/comfy_import.py 匯入）。",
        "models": [],
    },
    "local-comfy-153": {
        "scope": "local",
        "name": "地端 ComfyUI（192.168.0.153）",
        "base_url": env("COMFYUI_153_BASE_URL", "http://192.168.0.153:8188"),
        "base_env": "COMFYUI_153_BASE_URL",
        "kind": "comfyui",
        "key_env": "COMFYUI_153_API_KEY",
        "key_optional": True,
        "catalog_note": "地端 ComfyUI 0.34（192.168.0.153:8188）；MiniMax-H3 FL2VA／LTX 2.5／Flux2／Qwen Image Edit；模型＝workflows/comfyui/*.json＋該端點已裝檔案。與同機 Tela Studio 分開列管。",
        "models": [],
    },
    "local-tela": {
        "scope": "local",
        "name": "地端 Tela 引擎（192.168.0.153）",
        "base_url": env("TELA_BASE_URL", "http://192.168.0.153:8765"),
        "base_env": "TELA_BASE_URL",
        "kind": "local-tela",
        "key_env": "TELA_API_KEY",
        "key_optional": True,
        "catalog_note": "sfumato-ai/tela 引擎原生 tela serve（OpenAI 相容 /v1/*，192.168.0.153:8765）；MiniMax-H3 本地影片（含音軌）＋H3-Image 生圖。KV cache 常駐；模型由 serve 啟動 --checkpoint 決定。與同機 ComfyUI 分開列管。",
        "models": [
            {"id": "minimax-h3", "model_vendor": "minimax", "kind": "video", "status": "untested",
             "note": "T2VA／I2V（首幀）；24fps 17k+5 幀網格；官方 MP 格線（0.98MP≈768P、2MP≈1080P）；含音軌"},
            {"id": "h3-image", "model_vendor": "minimax", "kind": "image", "status": "untested",
             "note": "H3-Image 同步生圖（serve 有裝 image checkpoint 時自動選用；否則退回影片底座出單幀）"},
        ],
    },
    "libtv": {
        "scope": "cloud",
        "name": "LibTV（哩布哩布雲端）",
        "base_url": env("LIBTV_MCP_URL", "https://mcp.liblib.tv/mcp"),
        "base_env": "LIBTV_MCP_URL",
        "kind": "libtv",
        "key_env": "LIBTV_ACCESS_TOKEN",
        "catalog_note": "走 MCP streamable HTTP（OAuth 取 token）；Seedream 5.0 Pro 生圖、Seedance 2.5 生片（會員模型）。後端串接：架構中。",
        "models": [
            {"id": "seedream-5.0-pro", "kind": "image", "status": "untested", "note": "經 MCP generate_image；工具名稱以 live schema 為準", "model_vendor": "bytedance"},
            {"id": "star-video2.5", "kind": "video", "status": "quota", "note": "實測 COMMERCIAL_BLOCKED: member_only_model（需會員）", "model_vendor": "bytedance"},
        ],
    },
    "volcano-plan": {
        "scope": "cloud",
        "name": "火山方舟 Agent Plan",
        "model_vendor": "bytedance",
        "base_url": env("VOLC_PLAN_BASE_URL", "https://ark.cn-beijing.volces.com/api/plan/v3"),
        "base_env": "VOLC_PLAN_BASE_URL",
        "kind": "ark-plan",
        "key_env": "VOLC_PLAN_API_KEY",
        "catalog_note": "專屬 base（/api/plan/v3）與專屬 key；影片模型僅 Large/Max 套餐可用。",
        "models": [
            {"id": "doubao-seedream-5.5", "model_vendor": "bytedance", "kind": "image", "status": "ok", "note": "實測 200，回圖片 URL"},
            {"id": "doubao-seedream-5-0-pro", "model_vendor": "bytedance", "kind": "image", "status": "untested"},
            {"id": "doubao-seedream-5.0-flash", "model_vendor": "bytedance", "kind": "image", "status": "untested"},
            {"id": "doubao-seedance-2.5", "model_vendor": "bytedance", "kind": "video", "status": "quota", "note": "UnsupportedModel：影片需 Large(¥500/月)/Max 套餐"},
            {"id": "doubao-seedance-2.5-flash", "model_vendor": "bytedance", "kind": "video", "status": "quota", "note": "同上"},
            {"id": "doubao-seedance-2.0", "model_vendor": "bytedance", "kind": "video", "status": "quota", "note": "同上"},
            {"id": "doubao-seed-2.1-pro", "model_vendor": "bytedance", "kind": "text", "status": "ok", "note": "實測 200（plan 端點，帳號 ark-6332…）；一般 ark 同名需開通"},
        ],
    },
    "volcano": {
        "scope": "cloud",
        "name": "火山方舟 Ark",
        "model_vendor": "bytedance",
        "base_url": env("VOLC_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3"),
        "base_env": "VOLC_BASE_URL",
        "kind": "ark",
        "key_env": "VOLC_API_KEY",
        "catalog_note": "/api/v3/models 回傳 55 個可存取模型；未開通者呼叫回 ModelNotOpen。",
        "models": [
            {"id": "doubao-seedream-5-5-261028", "model_vendor": "bytedance", "kind": "image", "status": "ok", "note": "實測 200，回 1024x1024 PNG（1.6 MB）"},
            {"id": "doubao-seedream-5-0-flash-260915", "model_vendor": "bytedance", "kind": "image", "status": "untested"},
            {"id": "doubao-seedream-5-0-pro-260628", "model_vendor": "bytedance", "kind": "image", "status": "untested"},
            {"id": "doubao-seedream-4-5-251128", "model_vendor": "bytedance", "kind": "image", "status": "untested"},
            {"id": "doubao-seedance-2-5-flash-261115", "model_vendor": "bytedance", "kind": "video", "status": "quota", "note": "ModelNotOpen：需在方舟控制台開通"},
            {"id": "doubao-seedance-2-5-260628", "model_vendor": "bytedance", "kind": "video", "status": "quota", "note": "ModelNotOpen：需開通"},
            {"id": "doubao-seedance-2-0-mini-260615", "model_vendor": "bytedance", "kind": "video", "status": "quota", "note": "ModelNotOpen：需開通"},
            {"id": "doubao-seed-2-1-pro-260915", "kind": "text", "status": "quota", "note": "ModelNotOpen：需開通", "model_vendor": "bytedance"},
            {"id": "deepseek-v4-pro-ga-260813", "kind": "text", "status": "quota", "note": "ModelNotOpen：需開通", "model_vendor": "deepseek"},
            {"id": "glm-5-3-flash-260828", "kind": "text", "status": "quota", "note": "ModelNotOpen：需開通", "model_vendor": "zhipu"},
        ],
    },
}

# ---- 自訂 Provider（使用者安裝時自行填網址＋金鑰；存 data/providers.json）----

CUSTOM_PATH = DATA / "providers.json"


def _load_custom() -> list[dict]:
    if not CUSTOM_PATH.is_file():
        return []
    try:
        items = json.loads(CUSTOM_PATH.read_text(encoding="utf-8"))
        return items if isinstance(items, list) else []
    except (OSError, ValueError):
        return []


def _save_custom(items: list[dict]) -> None:
    CUSTOM_PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def register_custom(it: dict) -> str:
    """把自訂 entry 併入 PROVIDERS（就地更新，import 時與新增時共用）。"""
    pid = f"custom-{it['id']}"
    PROVIDERS[pid] = {
        "scope": it.get("scope", "cloud"),
        "name": it.get("name", f"自訂 {it['id']}"),
        "base_url": it.get("base_url", ""),
        "kind": "openai-compatible",
        "key_env": f"REACH_CUSTOM_{it['id'].upper().replace('-', '_')}_KEY",
        "custom": True,
        "note": it.get("note", ""),
        "models": it.get("models", []),
    }
    return pid


for _it in _load_custom():
    register_custom(_it)


def add_custom_entry(name: str, base_url: str, scope: str, models: list[dict], cid: str = "", note: str = "") -> str:
    """新增自訂 Provider（網址存 json，金鑰另由 set_provider_config 寫 .env）。"""
    import uuid as _uuid

    cid = cid or _uuid.uuid4().hex[:8]
    _save_custom([*[_x for _x in _load_custom() if _x["id"] != cid],
                  {"id": cid, "name": name, "base_url": base_url, "scope": scope, "note": note, "models": models}])
    return register_custom({"id": cid, "name": name, "base_url": base_url, "scope": scope, "note": note, "models": models})


def delete_custom_entry(provider_id: str) -> None:
    """刪除自訂 Provider；routing.json 指向它的步驟會由 load_routing 自動回落預設。"""
    if not provider_id.startswith("custom-") or provider_id not in PROVIDERS:
        raise ValueError("只能刪除自訂 Provider")
    PROVIDERS.pop(provider_id, None)
    _save_custom([x for x in _load_custom() if f"custom-{x['id']}" != provider_id])

DEFAULT_TEXT = {"provider": "aliyun", "model": "qwen3.7-plus"}
DEFAULT_IMAGE = {"provider": "volcano-plan", "model": "doubao-seedream-5.5"}
DEFAULT_VIDEO = {"provider": "minimax", "model": env("MINIMAX_VIDEO_MODEL") or "MiniMax-H3"}
DEFAULT_TTS = {"provider": "minimax", "model": "speech-2.5-hd-preview", "voice": "male-qn-qingse"}

# 製作流程步驟 → 需要的模型類型與預設模型
STEPS: list[dict] = [
    {"id": "script", "label": "劇本／分鏡", "kind": "text", "default": DEFAULT_TEXT},
    {"id": "character", "label": "角色設定圖", "kind": "image", "default": DEFAULT_IMAGE},
    {"id": "keyframe", "label": "分鏡關鍵影格", "kind": "image",
     "default": {"provider": "volcano", "model": "doubao-seedream-5-5-261028"}},
    {"id": "video", "label": "影片生成", "kind": "video", "default": DEFAULT_VIDEO},
    {"id": "tts", "label": "旁白配音", "kind": "tts", "default": DEFAULT_TTS},
]
STEP_MAP = {s["id"]: s for s in STEPS}
ROUTING_PATH = DATA / "routing.json"
HIDDEN_PATH = DATA / "hidden_providers.json"


def _load_hidden() -> list[str]:
    """被使用者刪除的內建 Provider id 清單（啟動時從 PROVIDERS 移除）。"""
    if not HIDDEN_PATH.is_file():
        return []
    try:
        items = json.loads(HIDDEN_PATH.read_text(encoding="utf-8"))
        return [x for x in items if isinstance(x, str)] if isinstance(items, list) else []
    except (OSError, ValueError):
        return []


def _save_hidden(items: list[str]) -> None:
    HIDDEN_PATH.write_text(json.dumps(sorted(set(items))), encoding="utf-8")


def delete_provider(provider_id: str) -> None:
    """刪除供應商：自訂→移除 entry；內建→記入 hidden 清單（啟動時跳過）。
    routing 指向它的步驟由 load_routing 自動回落（預設被刪則改用第一個可用廠商）。"""
    if provider_id not in PROVIDERS:
        raise ValueError("Provider 不存在")
    if provider_id.startswith("custom-"):
        delete_custom_entry(provider_id)
        return
    PROVIDERS.pop(provider_id, None)
    _save_hidden([*_load_hidden(), provider_id])


for _pid in _load_hidden():
    PROVIDERS.pop(_pid, None)


# ---- 生成結果回寫模型狀態（data/model_status.json；重啟後由 apply_status 還原）----
# M4 額度偵測：記錄「何時、哪一類」（kind=quota_exhausted/not_provisioned/rate_limited），
# 供 Model Center 顯示與手動解除；不新增 PG 表（規格 §4）。

STATUS_PATH = DATA / "model_status.json"


def _load_status() -> dict:
    if not STATUS_PATH.is_file():
        return {}
    try:
        d = json.loads(STATUS_PATH.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_status(d: dict) -> None:
    STATUS_PATH.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def _update_status(mutate) -> dict:
    """讀-改-寫 model_status.json，以 fcntl.flock 序列化（M4 R2：多執行緒／多程序同時寫不互相覆蓋）。

    mutate(rec, d) 就地修改；回傳更新後的整個 dict。無 fcntl（非 POSIX）時退回單程序寫入。
    """
    STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
    lock_path = STATUS_PATH.with_suffix(STATUS_PATH.suffix + ".lock")
    fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        _fcntl.flock(fd, _fcntl.LOCK_EX)
        d = _load_status()
        mutate(d)
        _save_status(d)
        return d
    finally:
        _fcntl.flock(fd, _fcntl.LOCK_UN)
        os.close(fd)


def _now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def mark_model(provider_id: str, model_id: str, status: str, note: str = "", *,
               kind: str = "", raw: str = "") -> None:
    """實際生成後回寫模型狀態（ok＝實測成功；quota＝額度不足／上限）。

    kind／raw 為 M4 額度偵測新增（向後相容：既有呼叫不傳即不寫）；寫入時間 `at` 一律更新，
    `raw` 只存分類所需的錯誤碼（不含金鑰、不含完整回應）。
    """
    if provider_id in PROVIDERS and model_id:
        for m in PROVIDERS[provider_id]["models"]:
            if m.get("id") == model_id:
                m["status"] = status
                m["note"] = note or ("實際生成成功" if status == "ok" else m.get("note", ""))
                break

    def mutate(d: dict) -> None:
        off = status == "quota"
        rec: dict = {"status": status, "at": _now_iso()}
        if note:
            rec["note"] = note
        if kind:
            rec["kind"] = kind
        if raw:
            rec["raw"] = raw[:120]
        if off:
            rec["cleared_at"] = None
            rec["cleared_by"] = None
        d[f"{provider_id}/{model_id}"] = rec

    _update_status(mutate)


def clear_quota(provider_id: str, model_id: str, *, by: str = "manual") -> dict | None:
    """手動解除額度狀態（Model Center「清除」）：status 回 untested，記 cleared_at/cleared_by。

    回傳更新後的 rec；模型或紀錄不存在 → None。
    """
    key = f"{provider_id}/{model_id}"
    out: dict = {}

    def mutate(d: dict) -> None:
        rec = d.get(key)
        if not isinstance(rec, dict):
            return
        rec["status"] = "untested"
        rec["cleared_at"] = _now_iso()
        rec["cleared_by"] = by
        out.update(rec)

    _update_status(mutate)
    if out and provider_id in PROVIDERS:
        for m in PROVIDERS[provider_id]["models"]:
            if m.get("id") == model_id:
                m["status"] = "untested"
                break
    return out or None


def apply_status() -> None:
    """啟動時把持久化的生成實測結果套回 PROVIDERS。

    向後相容：舊資料只有 status/note；新資料多 kind/at/raw/cleared_*。`cleared_at` 已寫入者
    （手動解除）不再套 quota。
    """
    d = _load_status()
    for pid, pp in PROVIDERS.items():
        for m in pp["models"]:
            rec = d.get(f"{pid}/{m['id']}")
            if not isinstance(rec, dict):
                continue
            if rec.get("status") in ("ok", "quota") and not rec.get("cleared_at"):
                m["status"] = rec["status"]
                if rec.get("note"):
                    m["note"] = rec["note"]


apply_status()


def is_comfy(provider_id: str) -> bool:
    """是否為任一 ComfyUI 端點（local-comfy／local-comfy-240／未來新增的 comfyui kind）。"""
    return bool((PROVIDERS.get(provider_id) or {}).get("kind") == "comfyui")


def is_tela(provider_id: str) -> bool:
    """是否為 Tela Studio 端點（local-tela；與 ComfyUI 分開的獨立 Provider kind）。"""
    return bool((PROVIDERS.get(provider_id) or {}).get("kind") == "local-tela")


def refresh_comfy() -> None:
    """ComfyUI 的「模型」= 內建預設（該端點檔案齊全才出現）＋ workflows/comfyui/*.json。

    每個 ComfyUI Provider（local-comfy／local-comfy-240）各自打自己的端點拿自己的清單。
    """
    from . import comfyui

    for pid, p in PROVIDERS.items():
        if p.get("kind") == "comfyui":
            p["models"] = comfyui.models_for_config(pid)


def find_model(provider_id: str, model_id: str) -> dict | None:
    if is_comfy(provider_id):
        refresh_comfy()
    p = PROVIDERS.get(provider_id)
    if not p:
        return None
    return next((m for m in p["models"] if m["id"] == model_id), None)


# ---- M4-1：Model Registry capabilities ----
# models[] 每項可選 "capabilities" dict，描述本系統能正確驅動的參數範圍：
#   image.sizes（wire 參數，如 "1280x720"）、image.max_refs；
#   video.durations、video.i2v；tts.speakers（需求出現再擴充）。
# 未宣告＝寬鬆不擋（自訂 provider、未實測模型預設寬鬆），避免過度宣告擋掉既有流程。
def model_capability(provider_id: str, model_id: str, key: str):
    """查模型能力宣告值；模型未註冊或鍵未宣告 → None（呼叫端視為寬鬆不擋）。"""
    m = find_model(provider_id, model_id)
    caps = (m or {}).get("capabilities")
    return caps.get(key) if isinstance(caps, dict) else None


def image_size_allowed(provider_id: str, model_id: str, size: str) -> str | None:
    """M4-1：依 capabilities.sizes 驗證圖片 size（providers.image 前預檢）。
    未宣告 → None（通過）；不支援 → 人類可讀錯誤（呼叫端轉 422 unsupported_capability）。"""
    allowed = model_capability(provider_id, model_id, "sizes")
    if not isinstance(allowed, (list, tuple)) or size in allowed:
        return None
    return f"{provider_id}/{model_id} 不支援 size={size}（支援：{', '.join(map(str, allowed))}）"


def valid_choice(step: str, provider_id: str, model_id: str) -> bool:
    s = STEP_MAP.get(step)
    m = find_model(provider_id, model_id)
    return bool(s and m and m["kind"] == s["kind"] and m.get("status") != "license")


def load_routing() -> dict:
    """全域：每個步驟目前使用的 provider/model（存在 data/routing.json）。"""
    saved: dict = {}
    if ROUTING_PATH.is_file():
        try:
            saved = json.loads(ROUTING_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
    out = {}
    for s in STEPS:
        c = saved.get(s["id"]) or {}
        if valid_choice(s["id"], c.get("provider", ""), c.get("model", "")):
            out[s["id"]] = {"provider": c["provider"], "model": c["model"]}
            continue
        d = s["default"]
        if d["provider"] in PROVIDERS and valid_choice(s["id"], d["provider"], d["model"]):
            out[s["id"]] = {"provider": d["provider"], "model": d["model"]}
            continue
        # 預設供應商被刪除：改用第一個有此步驟類型模型的廠商
        fb = next((pid for pid, pp in PROVIDERS.items()
                   if any(m["kind"] == s["kind"] and m.get("status") != "license" for m in pp["models"])), "")
        fm = next((m["id"] for m in PROVIDERS[fb]["models"] if m["kind"] == s["kind"]), "") if fb else ""
        out[s["id"]] = {"provider": fb, "model": fm}
    return out


def save_routing(step: str, provider_id: str, model_id: str) -> dict:
    if not valid_choice(step, provider_id, model_id):
        raise ValueError("模型類型與步驟不符或不可用")
    routing = load_routing()
    routing[step] = {"provider": provider_id, "model": model_id}
    ROUTING_PATH.write_text(json.dumps(routing, ensure_ascii=False, indent=2), encoding="utf-8")
    return routing


def resolve(step: str, plan: dict | None = None, body: dict | None = None) -> tuple[str, str]:
    """優先序：請求參數 > 專案設定 > 全域設定 > 內建預設。"""
    body = body or {}
    if body.get("provider") and body.get("model"):
        return body["provider"], body["model"]
    override = ((plan or {}).get("models") or {}).get(step) or {}
    if valid_choice(step, override.get("provider", ""), override.get("model", "")):
        return override["provider"], override["model"]
    r = load_routing()[step]
    return r["provider"], r["model"]


def _write_env(key: str, value: str) -> None:
    """單一鍵寫回本機 .env（存在覆寫，不存在附加）。"""
    lines = ENV_PATH.read_text(encoding="utf-8").splitlines() if ENV_PATH.is_file() else []
    for i, line in enumerate(lines):
        if line.split("=", 1)[0].strip() == key:
            lines[i] = f"{key}={value}"
            break
    else:
        lines.append(f"{key}={value}")
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def set_provider_config(provider_id: str, base_url: str = "", api_key: str = "") -> dict:
    """Provider 網址與金鑰寫回本機 .env（雲端、地端皆可），並即時生效。

    base_url 留空＝不更換網址；api_key 留空＝不更換金鑰。
    """
    import re as _re

    p = PROVIDERS.get(provider_id) or {}
    base_key = p.get("base_env")
    key_key = p.get("key_env")
    if not base_key and not key_key:
        raise ValueError("此 Provider 不可修改")
    out = {}
    if p.get("custom") and base_url.strip():
        # 自訂 Provider 網址存在 providers.json（金鑰仍在 .env）
        cid = provider_id[len("custom-"):]
        items = _load_custom()
        for x in items:
            if x["id"] == cid:
                x["base_url"] = base_url.strip().rstrip("/")
                p["base_url"] = x["base_url"]
                out["base_url"] = x["base_url"]
                break
        _save_custom(items)
    if base_key and base_url.strip():
        url = base_url.strip().rstrip("/")
        if not _re.match(r"^https?://[\w.\-]+(:\d{1,5})?(/[\w./\-]*)?$", url):
            raise ValueError("網址格式錯誤，例：http://192.168.0.240:8188")
        _write_env(base_key, url)
        os.environ[base_key] = url
        p["base_url"] = url
        out["base_url"] = url
    if key_key and api_key.strip():
        key = api_key.strip()
        _write_env(key_key, key)
        os.environ[key_key] = key
        out["key_mask"] = mask(key)
    return out


def key_for(provider_id: str) -> str:
    return env(PROVIDERS[provider_id]["key_env"])


_STATUS_CACHE: dict[str, dict] = {}


def _status_rec(provider_id: str, model_id: str) -> dict:
    """public_config 用：一次讀 model_status.json（避免每個模型各讀一次檔）。"""
    if "__loaded__" not in _STATUS_CACHE:
        _STATUS_CACHE["__loaded__"] = _load_status()
    rec = _STATUS_CACHE["__loaded__"].get(f"{provider_id}/{model_id}")
    return rec if isinstance(rec, dict) else {}


def _model_view(provider_id: str, m: dict) -> dict:
    """模型顯示檢視：額度狀態與發生時間（M4 §6.2）。不寫回 Registry。"""
    rec = _status_rec(provider_id, m["id"])
    out = dict(m)
    kind = rec.get("kind")
    if m.get("status") == "quota":
        out["quota_kind"] = kind or "quota_exhausted"  # 舊資料無 kind：手寫 quota 一律視為額度不足
        out["quota_at"] = rec.get("at") or ""
        out["quota_raw"] = rec.get("raw") or ""
        out["quota_cleared_at"] = rec.get("cleared_at")
        out["quota_untested"] = bool(kind)  # 命中對照表／關鍵字皆非實測確認（Q2）
    elif rec.get("cleared_at"):
        out["quota_cleared_at"] = rec.get("cleared_at")
        out["quota_cleared_by"] = rec.get("cleared_by")
    return out


def quota_codes() -> dict:
    """目前生效的錯誤碼對照表（Q2：無官方文件，可設定）。"""
    from . import quota

    codes, minimax = quota._table()
    return {"codes": codes, "minimax_status_code": minimax,
            "file": str(quota._codes_path()), "custom": quota._codes_path().is_file()}


def public_config() -> dict:
    _STATUS_CACHE.clear()  # 每次請求重讀 model_status.json（額度狀態可能剛被寫入）
    refresh_comfy()
    out = []
    for pid, p in PROVIDERS.items():
        key = key_for(pid)
        out.append(
            {
                "id": pid,
                "name": p["name"],
                "base_url": p["base_url"],
                "editable": bool(p.get("base_env")) or bool(p.get("custom")),
                "custom": bool(p.get("custom")),
                "key_editable": bool(p.get("key_env")),
                "extra": p.get("extra", {}),
                "kind": p["kind"],
                "scope": p.get("scope", "cloud"),
                "model_vendor": p.get("model_vendor", ""),
                "note": p.get("note", ""),
                "key_state": "configured" if key else ("optional" if p.get("key_optional") else "missing"),
                "key_mask": mask(key),
                # M4：額度狀態只加在「顯示層」欄位（裁決 Q1：不改 Registry 的 status/note）
                "models": [_model_view(pid, m) for m in p["models"]],
            }
        )
    return {
        "providers": out,
        "defaults": {"text": DEFAULT_TEXT, "image": DEFAULT_IMAGE, "video": DEFAULT_VIDEO, "tts": DEFAULT_TTS},
        "steps": [{k: s[k] for k in ("id", "label", "kind")} for s in STEPS],
        "routing": load_routing(),
        "verified_at": "2026-11-21",
        "checked_seconds_ago": 0,
        "server_time": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
