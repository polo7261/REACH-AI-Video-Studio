"""三家 Provider 的真實呼叫（阿里閘道 / MiniMax / 火山 Ark）。

全部同步 requests；錯誤統一轉成 ProviderError（訊息含 provider 原始摘要）。
"""

from __future__ import annotations

import base64
import functools
import json
import os
import sys
import time
from typing import Any

import requests

from . import comfyui
from . import quota as _quota
from . import tela as _tela
from .config import PROVIDERS, key_for, mark_model
from .services import preauth as _preauth


def _gate(kind: str, provider: str, model: str, *, node_kind: str | None = None) -> None:
    """出口閘門包裝（M4_PREAUTH_SPEC §3.2）：PreauthDenied → ProviderError（code 帶語義）。"""
    try:
        _preauth.preauth_gate(kind, provider, model, node_kind=node_kind)
    except _preauth.PreauthDenied as exc:
        raise ProviderError(provider, str(exc), code=exc.code) from exc


TIMEOUT = 120


def _quota_like(msg: str) -> bool:
    """額度類文字（M4：改由 quota.classify_message 判定，含「額度／餘額／balance／quota／insufficient」）。

    保留原簽名與 bool 回傳：既有呼叫點（_mark_gen、video_poll）不需改。
    """
    return _quota.classify_message(str(msg)) == _quota.QUOTA_EXHAUSTED


def _mark_gen(fn):
    """生成函式（簽名 (provider, model, ...)）成功回寫 ok；額度類錯誤回寫 quota。

    M4 P1a：同時回填 generation_requests 終態（succeeded／failed；grant 在 contextvar 時）。
    """
    @functools.wraps(fn)
    def wrapper(provider, model, *a, **kw):
        grant = _preauth.current_grant.get()
        try:
            out = fn(provider, model, *a, **kw)
        except ProviderError as exc:
            kind = _quota.classify(exc)
            if kind in (_quota.QUOTA_EXHAUSTED, _quota.NOT_PROVISIONED):
                mark_model(provider, model, "quota", note=_quota.user_message(kind, provider, model)[:100],
                           kind=kind, raw=str(exc)[:120])
            _preauth.finish_grant(grant, status="failed", message=str(exc)[:200])
            raise
        mark_model(provider, model, "ok", note="實際生成成功")
        _preauth.finish_grant(grant, status="succeeded")
        return out
    return wrapper


# ---------- LibTV（MCP streamable HTTP；架構中：工具名稱／參數以 live schema 為準） ----------

def _libtv_rpc(session: "requests.Session", payload: dict, timeout: int) -> dict:
    url = _base("libtv")
    try:
        r = session.post(url, json=payload, timeout=timeout)
    except requests.RequestException as exc:
        raise ProviderError("libtv", f"連線失敗：{exc.__class__.__name__}") from exc
    if r.status_code >= 400:
        raise ProviderError("libtv", _err_text(r), r.status_code, _err_meta(r))
    if "text/event-stream" in r.headers.get("Content-Type", ""):
        for line in r.text.splitlines():
            if line.startswith("data:"):
                try:
                    body = json.loads(line[5:].strip())
                except ValueError:
                    continue
                if body.get("id") == payload.get("id"):
                    return body
        raise ProviderError("libtv", "SSE 回應中沒有對應 id 的結果")
    try:
        return r.json()
    except ValueError as exc:
        raise ProviderError("libtv", f"非 JSON 回應：{r.text[:120]}") from exc


def _libtv_call(tool: str, arguments: dict, timeout: int = 600) -> dict:
    """呼叫 LibTV MCP 工具；回傳 content[0].text 的 JSON（非 JSON 時包成 {text, raw}）。"""
    token = key_for("libtv")
    if not token:
        raise ProviderError("libtv", "缺少 LIBTV_ACCESS_TOKEN（由 LibTV OAuth 取得；後端串接：架構中）")
    session = requests.Session()
    session.headers.update({**_headers("libtv"), "Accept": "application/json, text/event-stream"})
    init = _libtv_rpc(session, {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                   "clientInfo": {"name": "reach-video", "version": "1.0"}},
    }, timeout=60)
    if "error" in init:
        raise ProviderError("libtv", f"initialize 失敗：{str(init['error'])[:160]}")
    call = _libtv_rpc(session, {
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": tool, "arguments": arguments},
    }, timeout=timeout)
    if "error" in call:
        raise ProviderError("libtv", f"{tool} 失敗：{str(call['error'])[:200]}")
    content = ((call.get("result") or {}).get("content") or [{}])[0]
    text = content.get("text") or ""
    try:
        return json.loads(text)
    except ValueError:
        return {"text": text, "raw": call.get("result")}


class ProviderError(RuntimeError):
    def __init__(self, provider: str, message: str, code: Any = None, meta: dict | None = None):
        super().__init__(f"[{provider}] {message}")
        self.provider = provider
        self.code = code
        # M4：結構化錯誤欄位（error.type／error.code／base_resp.status_code）供 quota.classify 判斷
        self.meta = meta or {}


def _comfy(provider: str, fn, *args, **kw):
    comfyui._PREAUTH_REQUIRED = True  # 第二道閘門（規格 §3.2：防直接從 comfyui 呼叫）
    try:
        return fn(*args, **kw)
    except comfyui.ComfyError as exc:
        raise ProviderError(provider, str(exc)) from exc
    finally:
        comfyui._PREAUTH_REQUIRED = False


def _is_comfy(provider: str) -> bool:
    """provider 是否為任一 ComfyUI 端點（依 PROVIDERS 的 kind，不寫死 id）。"""
    return bool((PROVIDERS.get(provider) or {}).get("kind") == "comfyui")


def _is_tela(provider: str) -> bool:
    """provider 是否為 Tela Studio 端點（與 ComfyUI 分開的 kind=local-tela）。"""
    return bool((PROVIDERS.get(provider) or {}).get("kind") == "local-tela")


def _headers(provider: str) -> dict[str, str]:
    key = key_for(provider)
    if not key:
        raise ProviderError(provider, "API key 未設定")
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def _base(provider: str) -> str:
    return PROVIDERS[provider]["base_url"].rstrip("/")


def _post(provider: str, path: str, payload: dict, timeout: int = TIMEOUT) -> dict:
    try:
        r = requests.post(_base(provider) + path, headers=_headers(provider), json=payload, timeout=timeout)
    except requests.RequestException as exc:
        raise ProviderError(provider, f"連線失敗：{exc.__class__.__name__}") from exc
    if r.status_code >= 400:
        raise ProviderError(provider, _err_text(r), r.status_code, _err_meta(r))
    try:
        return r.json()
    except ValueError as exc:
        raise ProviderError(provider, f"非 JSON 回應：{r.text[:120]}") from exc


def _post_url(url: str, payload: dict, provider: str = "minimax", timeout: int = 120) -> dict:
    try:
        r = requests.post(url, headers=_headers(provider), json=payload, timeout=timeout)
    except requests.RequestException as exc:
        raise ProviderError(provider, f"連線失敗：{exc.__class__.__name__}") from exc
    if r.status_code >= 400:
        raise ProviderError(provider, _err_text(r), r.status_code, _err_meta(r))
    try:
        return r.json()
    except ValueError as exc:
        raise ProviderError(provider, f"非 JSON 回應：{r.text[:120]}") from exc


def _get_url(url: str, params: dict, provider: str = "minimax", timeout: int = 60) -> dict:
    try:
        r = requests.get(url, headers=_headers(provider), params=params, timeout=timeout)
    except requests.RequestException as exc:
        raise ProviderError(provider, f"連線失敗：{exc.__class__.__name__}") from exc
    if r.status_code >= 400:
        raise ProviderError(provider, _err_text(r), r.status_code, _err_meta(r))
    return r.json()


def _minimax_v2_root() -> str:
    base = _base("minimax").rstrip("/")
    return base[:-3] if base.endswith("/v1") else base


def _get(provider: str, path: str, params: dict | None = None, timeout: int = 60) -> dict:
    try:
        r = requests.get(_base(provider) + path, headers=_headers(provider), params=params or {}, timeout=timeout)
    except requests.RequestException as exc:
        raise ProviderError(provider, f"連線失敗：{exc.__class__.__name__}") from exc
    if r.status_code >= 400:
        raise ProviderError(provider, _err_text(r), r.status_code, _err_meta(r))
    return r.json()


def _err_meta(r: requests.Response) -> dict:
    """M4：結構化錯誤欄位（OpenAI error.type/code、MiniMax base_resp.status_code）。

    不含金鑰；只取分類所需欄位。非 JSON 或格式未知 → 空 dict（落到關鍵字判斷）。
    """
    meta: dict = {"http_status": r.status_code}
    try:
        body = r.json()
    except ValueError:
        return meta
    if not isinstance(body, dict):
        return meta
    err = body.get("error")
    if isinstance(err, dict):
        for k in ("type", "code"):
            if err.get(k) is not None:
                meta[k] = err[k]
    base = body.get("base_resp") or {}
    if isinstance(base, dict):
        if base.get("status_code") not in (None, 0):
            meta["status_code"] = base.get("status_code")
        if base.get("status_msg"):
            meta["status_msg"] = base.get("status_msg")
    for k in ("status", "status_msg", "code"):
        if k not in meta and isinstance(body.get(k), (str, int)):
            meta[k] = body[k]
    return meta


def _err_text(r: requests.Response) -> str:
    try:
        body = r.json()
    except ValueError:
        return r.text[:200]
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict):
            return str(err.get("message") or err.get("code") or err)[:240]
        if isinstance(err, str):
            return err[:240]
        base = body.get("base_resp") or {}
        if base.get("status_msg"):
            return f"{base.get('status_msg')} (code {base.get('status_code')})"
    return str(body)[:240]


def _minimax_ok(provider: str, body: dict) -> dict:
    base = body.get("base_resp") or {}
    code = base.get("status_code")
    if code not in (0, None):
        raise ProviderError(provider, base.get("status_msg") or f"status_code {code}", code,
                            {"status_code": code, "status_msg": base.get("status_msg") or ""})
    return body


# ---------------------------------------------------------------- text
def _mock_chat_reply(canned: str, messages: list[dict]) -> str:
    """REACH_MOCK_CHAT 的值：JSON envelope 字串，或 {使用者訊息: envelope} 分派表
    （依最後一則 user 訊息選取）。含 response_type 的 dict 視為單一 envelope，原樣回傳。"""
    try:
        parsed = json.loads(canned)
    except ValueError:
        return canned
    if isinstance(parsed, dict):
        if "response_type" in parsed:
            return canned  # 單一 envelope（不是分派表）
        last_user = next((m.get("content") for m in reversed(messages)
                          if m.get("role") == "user"), "")
        if last_user in parsed:
            return parsed[last_user]
        return next(iter(parsed.values()))
    return canned


_MOCK_WARNED = False


def _mock_chat_allowed() -> bool:
    """M3-r2：REACH_MOCK_CHAT 僅在 APP_ENV ∈ {development, test} 生效；其他環境忽略
    並照常呼叫 Provider（記一次 warning）。"""
    global _MOCK_WARNED
    canned = os.environ.get("REACH_MOCK_CHAT")
    if not canned:
        return False
    env = os.environ.get("APP_ENV", "").strip().lower()
    if env in ("development", "test"):
        return True
    if not _MOCK_WARNED:
        _MOCK_WARNED = True
        print("providers: REACH_MOCK_CHAT 已忽略（APP_ENV 非 development/test）", file=sys.stderr)
    return False


@_mark_gen
def chat(provider: str, model: str, messages: list[dict], max_tokens: int = 800, timeout: int = TIMEOUT) -> str:
    _gate("text", provider, model)
    # 除錯／e2e 用：REACH_MOCK_CHAT 設了固定回覆時直接回傳（不打任何付費模型）。
    if _mock_chat_allowed():
        return _mock_chat_reply(os.environ["REACH_MOCK_CHAT"], messages)
    if provider == "minimax":
        body = _post(provider, "/text/chatcompletion_v2", {"model": model, "messages": messages, "max_tokens": max_tokens}, timeout=timeout)
        body = _minimax_ok(provider, body)
        choices = body.get("choices") or []
        if not choices:
            raise ProviderError(provider, f"無 choices：{str(body)[:160]}")
        msg = choices[0].get("message") or {}
        return (msg.get("content") or "").strip()
    payload = {"model": model, "messages": messages, "max_tokens": max_tokens}
    if provider in ("volcano", "volcano-plan"):
        # VOLCANO-CHAT-TIMEOUT：方舟 doubao 文字模型預設開深度思考，實測劇本 prompt
        # 103.7s（帶角色描述會超過 TIMEOUT=120 被 ReadTimeout 砍掉）；關閉後同 prompt 36.2s。
        # 只影響火山系 chat，其他 provider 的 payload 一個位元組都不變。
        payload["thinking"] = {"type": "disabled"}
    body = _post(provider, "/chat/completions", payload, timeout=timeout)
    choices = body.get("choices") or []
    if not choices:
        raise ProviderError(provider, f"無 choices：{str(body)[:160]}")
    return (choices[0].get("message") or {}).get("content", "").strip()


# ---------------------------------------------------------------- image
@_mark_gen
def image(provider: str, model: str, prompt: str, size: str = "1024x1024",
          references: list[str] | None = None) -> dict:
    """回傳 {url|b64, raw}。MiniMax 回 url；阿里/火山走 OpenAI images 路由。"""
    _gate("image", provider, model)
    if _is_comfy(provider):
        return _comfy(provider, comfyui.run_image, model, prompt, size, references, provider_id=provider)
    if _is_tela(provider):
        try:
            return _tela.run_image(model, prompt, size, references, provider_id=provider)
        except _tela.TelaError as exc:
            raise ProviderError(provider, str(exc)) from exc
    if provider == "minimax":
        ratio = {"1280x720": "16:9", "720x1280": "9:16", "1024x1024": "1:1", "1024x768": "4:3"}.get(size, "1:1")
        body = _post(
            provider,
            "/image_generation",
            {"model": model, "prompt": prompt, "response_format": "url", "n": 1,
             "aspect_ratio": ratio, "prompt_optimizer": True},
            timeout=180,
        )
        body = _minimax_ok(provider, body)
        data = body.get("data") or {}
        urls = data.get("image_urls") or data.get("urls") or []
        if urls:
            return {"url": urls[0], "raw": body}
        if data.get("image_base64"):
            return {"b64": data["image_base64"], "raw": body}
        raise ProviderError(provider, f"圖片回應格式未知：{str(body)[:160]}")

    if provider == "libtv":
        res = _libtv_call("generate_image", {"prompt": prompt, "size": size, "model": model})
        if res.get("url"):
            return {"url": res["url"], "raw": res}
        if res.get("b64") or res.get("image_base64"):
            return {"b64": res.get("b64") or res.get("image_base64"), "raw": res}
        raise ProviderError("libtv", f"圖片回應格式未知：{str(res)[:160]}")

    payload = {"model": model, "prompt": prompt, "n": 1, "size": size, "response_format": "url"}
    if provider in ("volcano", "volcano-plan"):
        payload["watermark"] = False
        if references:
            payload["image"] = references if len(references) > 1 else references[0]
    body = _post(provider, "/images/generations", payload, timeout=180)
    items = body.get("data") or []
    if items:
        item = items[0]
        return {"url": item.get("url"), "b64": item.get("b64_json"), "raw": body}
    raise ProviderError(provider, f"圖片回應格式未知：{str(body)[:160]}")


def download(url: str, timeout: int = 120) -> bytes:
    _gate("free", "download", url)
    r = requests.get(url, timeout=timeout)
    if r.status_code >= 400:
        raise ProviderError("download", f"HTTP {r.status_code}")
    return r.content


# ---------------------------------------------------------------- tts
def _tts_bluemagpie(text: str, speaker: str = "hung_yi_lee", speed: float = 1.0) -> bytes:
    """地端 BlueMagpie（deploy/server_bluemagpie.py）：POST /v1/tts 回 wav bytes。"""
    base = _base("local-bluemagpie")
    key = key_for("local-bluemagpie")
    try:
        r = requests.post(
            base + "/v1/tts",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={"text": text, "speaker": speaker or "hung_yi_lee", "speed": float(speed)},
            timeout=600,
        )
    except requests.RequestException as exc:
        raise ProviderError("local-bluemagpie", f"連線失敗：{exc.__class__.__name__}") from exc
    if r.status_code >= 400:
        try:
            msg = (r.json() or {}).get("error", "")
        except ValueError:
            msg = ""
        raise ProviderError("local-bluemagpie", f"HTTP {r.status_code} {msg}".strip())
    if not r.content:
        raise ProviderError("local-bluemagpie", "TTS 無音訊資料")
    return r.content


@_mark_gen
def tts(provider: str, model: str, text: str, voice: str = "male-qn-qingse", speed: float = 1.0,
        pitch: int = 0, vol: float = 1.0, emotion: str = "") -> bytes:
    _gate("audio", provider, model, node_kind="tts")
    if provider == "local-bluemagpie":
        # voice 參數對應 BlueMagpie 語者 id（hung_yi_lee／female_voice）
        return _tts_bluemagpie(text, speaker=voice, speed=speed)
    if provider != "minimax":
        raise ProviderError(provider, "目前僅 MiniMax TTS 已打通")
    body = _post(
        provider,
        "/t2a_v2",
        {
            "model": model,
            "text": text,
            "stream": False,
            "voice_setting": {"voice_id": voice, "speed": float(speed), "vol": float(vol), "pitch": int(pitch)}
            | ({"emotion": emotion} if emotion else {}),
            "audio_setting": {"sample_rate": 32000, "bitrate": 128000, "format": "mp3", "channel": 1},
        },
        timeout=180,
    )
    body = _minimax_ok(provider, body)
    audio = (body.get("data") or {}).get("audio")
    if not audio:
        raise ProviderError(provider, "TTS 無音訊資料")
    # MiniMax t2a_v2 回的是 hex 字串；舊版相容 base64
    if isinstance(audio, str) and len(audio) % 2 == 0 and all(c in "0123456789abcdefABCDEF" for c in audio[:64]):
        return bytes.fromhex(audio)
    return base64.b64decode(audio)


# ---------------------------------------------------------------- video
def ark_resolution(value: str) -> str:
    """MiniMax 用 768P/1080P；Ark 用小寫 720p/1080p。"""
    v = (value or "720p").lower().replace("p", "")
    if v in ("480", "720", "1080", "1440", "2160"):
        return f"{v}p"
    return "720p"


RES_ALIAS = {"2K": "1440P", "4K": "2160P"}


def video_create(provider: str, model: str, prompt: str, duration: int = 6,
                 resolution: str = "768P", ratio: str = "16:9",
                 first_frame_data_uri: str | None = None, generate_audio: bool = True) -> dict:
    _gate("video", provider, model)
    resolution = RES_ALIAS.get(str(resolution).upper(), resolution)
    if provider == "minimax" and resolution.upper() in ("1440P", "2160P"):
        resolution = "1080P"  # MiniMax 最高 1080P
    if _is_comfy(provider):
        return _comfy(provider, comfyui.video_create, model, prompt, duration, resolution, ratio,
                      first_frame_data_uri, provider_id=provider)
    if _is_tela(provider):
        try:
            return _tela.video_create(model, prompt, duration, resolution, ratio,
                                      first_frame_data_uri, generate_audio=generate_audio,
                                      provider_id=provider)
        except _tela.TelaError as exc:
            raise ProviderError(provider, str(exc)) from exc
    if provider == "libtv":
        res = _libtv_call("generate_video", {"prompt": prompt, "duration": int(duration),
                                             "ratio": ratio, "resolution": resolution, "count": 1}, timeout=900)
        task = res.get("task_id") or res.get("taskId") or res.get("nodeId") or res.get("node_id") or res.get("id")
        if not task:
            raise ProviderError("libtv", f"無 task_id／node id：{str(res)[:200]}")
        return {"task_id": str(task), "raw": res, "api": "mcp"}

    if provider == "minimax" and str(model).startswith("MiniMax-H3"):
        content = [{"type": "text", "text": prompt}]
        if first_frame_data_uri:
            content.append({"type": "image_url", "image_url": {"url": first_frame_data_uri}, "role": "first_frame"})
        body = _post_url(
            _minimax_v2_root() + "/v2/video_generation",
            {"model": model, "content": content, "resolution": resolution,
             "duration": int(duration), "ratio": ratio, "generate_audio": bool(generate_audio)},
            timeout=120,
        )
        task = body.get("task_id") or (body.get("task") or {}).get("id")
        if not task:
            raise ProviderError(provider, f"無 task_id：{str(body)[:160]}")
        return {"task_id": task, "raw": body, "api": "v2"}

    if provider == "minimax":
        body = _post(
            provider,
            "/video_generation",
            {"model": model, "prompt": prompt, "duration": duration, "resolution": resolution},
            timeout=90,
        )
        task = body.get("task_id")
        base = body.get("base_resp") or {}
        if base.get("status_code") not in (0, None):
            raise ProviderError(provider, base.get("status_msg") or "建立任務失敗", base.get("status_code"),
                                {"status_code": base.get("status_code"), "status_msg": base.get("status_msg") or ""})
        if not task:
            raise ProviderError(provider, f"無 task_id：{str(body)[:160]}")
        return {"task_id": task, "raw": body}

    if provider == "volcano":
        body = _post(
            provider,
            "/contents/generations/tasks",
            {
                "model": model,
                "content": [{"type": "text", "text": prompt}],
                "ratio": ratio,
                "duration": duration,
                "resolution": ark_resolution(resolution),
                "watermark": False,
            },
            timeout=90,
        )
        if not body.get("id"):
            raise ProviderError(provider, f"無任務 id：{str(body)[:160]}")
        return {"task_id": body["id"], "raw": body}

    # aliyun 閘道：路由尚未確認，嘗試兩種常見路徑
    last: Exception | None = None
    for path in ("/videos/generations", "/video/generations"):
        try:
            body = _post(provider, path, {"model": model, "prompt": prompt, "duration": duration}, timeout=90)
            task = body.get("task_id") or body.get("id") or (body.get("output") or {}).get("task_id")
            if task:
                return {"task_id": task, "raw": body, "path": path}
        except ProviderError as exc:
            last = exc
    raise last or ProviderError(provider, "無法建立影片任務")


def _record_poll_failure(provider: str, model: str, msg: str) -> None:
    """M4：任務失敗訊息若屬額度／未開通 → 回寫 model_status（與同步生成同一套分類）。"""
    kind = _quota.classify_message(msg)
    if kind in (_quota.QUOTA_EXHAUSTED, _quota.NOT_PROVISIONED):
        mark_model(provider, model, "quota", note=_quota.user_message(kind, provider, model)[:100],
                   kind=kind, raw=msg[:120])


def video_poll(provider: str, task_id: str, model: str | None = None) -> dict:
    """回傳 {state: queued|running|succeeded|failed, url?, message?}。"""
    _gate("free", provider, model or "", node_kind="video_poll")  # poll 不耗額度（規格 §3.3 #7）
    if provider == "libtv":
        res = _libtv_call("read_node", {"nodeId": task_id}, timeout=120)
        status = str(res.get("status") or res.get("state") or "").lower()
        if status in ("succeeded", "success", "done"):
            url = res.get("url") or res.get("video_url") or ((res.get("content") or {}).get("url"))
            if not url:
                return {"state": "failed", "message": "成功但沒有 URL"}
            if model:
                mark_model(provider, model, "ok", note="實際生成成功")
            return {"state": "succeeded", "url": url, "raw": res}
        if status in ("failed", "cancelled", "canceled"):
            msg = str(res.get("error") or res)[:200]
            if model:
                _record_poll_failure(provider, model, msg)
            return {"state": "failed", "message": msg}
        return {"state": "running" if status else "queued", "raw": res}

    if _is_comfy(provider):
        return _comfy(provider, comfyui.poll, task_id, "video", provider_id=provider)
    if _is_tela(provider):
        try:
            st = _tela.poll(task_id, provider_id=provider)
        except _tela.TelaError as exc:
            raise ProviderError(provider, str(exc)) from exc
        if st["state"] == "succeeded" and model:
            mark_model(provider, model, "ok", note="實際生成成功")
        if st["state"] == "failed" and model:
            _record_poll_failure(provider, model, st.get("message") or "")
        return {k: v for k, v in st.items() if k != "raw"}
    if provider == "minimax" and str(model or "").startswith("MiniMax-H3"):
        # 注意：v2 查詢是「路徑參數」，用 query string 會忽略 task_id 回傳清單
        body = _get_url(_minimax_v2_root() + f"/v2/query/video_generation/{task_id}", {})
        task = body.get("task") or body
        status = (task.get("status") or "").lower()
        if status == "succeeded":
            url = (task.get("content") or {}).get("url") or task.get("url")
            if not url:
                return {"state": "failed", "message": "成功但沒有 URL"}
            if model:
                mark_model(provider, model, "ok", note="實際生成成功")
            return {"state": "succeeded", "url": url, "raw": task}
        if status in ("failed", "cancelled"):
            msg = str((task.get("error") or task))[:200]
            if model:
                _record_poll_failure(provider, model, msg)
            return {"state": "failed", "message": msg}
        return {"state": "running", "raw": task}
    if provider == "minimax":
        body = _get(provider, "/query/video_generation", {"task_id": task_id})
        body = _minimax_ok(provider, body)
        status = (body.get("status") or "").strip()
        if status == "Success":
            file_id = body.get("file_id")
            if not file_id:
                return {"state": "failed", "message": "Success 但無 file_id"}
            info = _get(provider, "/files/retrieve", {"file_id": file_id})
            url = (info.get("file") or {}).get("download_url")
            if not url:
                return {"state": "failed", "message": f"取檔失敗：{str(info)[:160]}"}
            if model:
                mark_model(provider, model, "ok", note="實際生成成功")
            return {"state": "succeeded", "url": url, "raw": body}
        if status in ("Fail", "Failed"):
            return {"state": "failed", "message": str(body)[:200]}
        return {"state": "running" if status in ("Processing", "Queueing", "Preparing") else "queued", "raw": body}

    if provider == "volcano":
        body = _get(provider, f"/contents/generations/tasks/{task_id}")
        status = body.get("status")
        if status == "succeeded":
            url = (body.get("content") or {}).get("video_url")
            if model:
                mark_model(provider, model, "ok", note="實際生成成功")
            return {"state": "succeeded", "url": url, "raw": body}
        if status in ("failed", "cancelled"):
            msg = str(body.get("error") or status)
            if model:
                _record_poll_failure(provider, model, msg)
            return {"state": "failed", "message": msg}
        return {"state": "running", "raw": body}

    body = _get(provider, f"/videos/generations/{task_id}")
    output = body.get("output") or {}
    status = (output.get("task_status") or body.get("status") or "").upper()
    if status in ("SUCCEEDED", "SUCCESS"):
        url = output.get("video_url") or (output.get("results") or [{}])[0].get("url")
        if model:
            mark_model(provider, model, "ok", note="實際生成成功")
        return {"state": "succeeded", "url": url, "raw": body}
    if status in ("FAILED", "CANCELED"):
        return {"state": "failed", "message": str(output.get("message") or body)[:200]}
    return {"state": "running", "raw": body}


def probe(provider: str) -> dict:
    """輕量連線測試：文字模型實打一次；Agent Plan 用圖片生成實測。"""
    _gate("free", provider, "", node_kind="probe")  # probe 本身不計價；內部 chat/image 出口再各自驗票
    started = time.time()
    if _is_comfy(provider):
        try:
            h = comfyui.health(provider)
            return {"ok": True, "model": ", ".join(h["workflows"]) or "（尚無 workflow）",
                    "reply": f"{h['gpu']} free {h['vram_free_gb']}/{h['vram_total_gb']}GB queue {h['queue']}",
                    "seconds": round(time.time() - started, 2)}
        except comfyui.ComfyError as exc:
            return {"ok": False, "model": "comfyui", "error": str(exc)[:200]}
    if _is_tela(provider):
        try:
            h = _tela.health(provider)
            return {"ok": True, "model": "Tela Studio",
                    "reply": f"v{h['version']} queue {'執行中' if h['active'] else '空閒'}"
                             f"{'，待排 ' + str(h['pending_count']) if h['pending_count'] else ''}",
                    "seconds": round(time.time() - started, 2)}
        except _tela.TelaError as exc:
            return {"ok": False, "model": "tela", "error": str(exc)[:200]}
    if provider in ("local-wan", "local-ltx", "local-bluemagpie", "local-h3"):
        health = local_wan_health(provider)
        names = {"local-ltx": "ltxv-2b", "local-wan": "wan2.2-ti2v-5b", "local-bluemagpie": "bluemagpie-48k", "local-h3": "minimax-h3-ncnn"}
        return {"ok": health["ok"], "model": names[provider],
                "reply": json.dumps(health.get("state") or {}, ensure_ascii=False)[:120],
                "error": health.get("error"), "seconds": round(time.time() - started, 2)}
    p = PROVIDERS.get(provider) or {}
    if p.get("custom"):
        base = p["base_url"].rstrip("/")
        try:
            r = requests.get(base + "/models", headers={"Authorization": f"Bearer {key_for(provider)}"}, timeout=15)
            if r.ok:
                ids = [m.get("id", "?") for m in (r.json().get("data") or [])][:10]
                return {"ok": True, "model": "/models", "reply": ", ".join(ids) or "（空清單）",
                        "seconds": round(time.time() - started, 2)}
            model = next((m["id"] for m in p["models"] if m["kind"] == "text"), None)
            if model:
                text = chat(provider, model, [{"role": "user", "content": "回覆兩個字：READY"}], max_tokens=8)
                return {"ok": True, "model": model, "reply": text[:40], "seconds": round(time.time() - started, 2)}
            return {"ok": False, "model": "/models", "error": f"HTTP {r.status_code}"}
        except (ProviderError, requests.RequestException, ValueError) as exc:
            return {"ok": False, "model": "/models", "error": str(exc)[:200]}
    if provider == "volcano-plan":
        try:
            res = image(provider, "doubao-seedream-5.5", "a small red dot on white background")
            return {
                "ok": True,
                "model": "doubao-seedream-5.5",
                "reply": "image url ok" if res.get("url") else "image bytes ok",
                "seconds": round(time.time() - started, 2),
            }
        except ProviderError as exc:
            return {"ok": False, "model": "doubao-seedream-5.5", "error": str(exc)[:220]}
    if provider == "libtv":
        session = requests.Session()
        try:
            session.headers.update({**_headers("libtv"), "Accept": "application/json, text/event-stream"})
            init = _libtv_rpc(session, {
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                           "clientInfo": {"name": "reach-video", "version": "1.0"}},
            }, timeout=30)
            if "error" in init:
                raise ProviderError("libtv", f"initialize 失敗：{str(init['error'])[:160]}")
            tools = _libtv_rpc(session, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, timeout=30)
            names = [t.get("name", "?") for t in (tools.get("result", {}).get("tools") or [])]
            return {"ok": True, "model": "MCP", "reply": f"MCP ok；tools: {', '.join(names) or '(無)'}",
                    "seconds": round(time.time() - started, 2)}
        except ProviderError as exc:
            return {"ok": False, "model": "MCP", "error": str(exc)[:200]}
    model = next((m["id"] for m in PROVIDERS[provider]["models"] if m["kind"] == "text"), None)
    if not model:
        return {"ok": False, "error": "沒有可測的文字模型"}
    try:
        text = chat(provider, model, [{"role": "user", "content": "回覆兩個字：READY"}], max_tokens=8)
        return {"ok": True, "model": model, "reply": text[:40], "seconds": round(time.time() - started, 2)}
    except ProviderError as exc:
        return {"ok": False, "model": model, "error": str(exc)[:200]}


# ---------------------------------------------------------------- local Wan 2.2
def local_wan_generate(
    prompt: str, *, provider: str = "local-wan", duration: float = 5, ratio: str = "16:9",
    resolution: str = "720P", negative: str = "", steps: int | None = None,
    timeout: int = 1800,
) -> dict:
    """呼叫地端同步端點（Wan 35331 / LTX 35332）；回 {url, meta}。"""
    _gate("video", provider, provider, node_kind="local_video")  # Q1：jobs=1＋gpu_seconds 估算（duration×1.0）
    base = _base(provider)
    payload = {
        "prompt": prompt,
        "negative_prompt": negative,
        "duration": float(duration),
        "ratio": ratio,
        "resolution": resolution,
    }
    if steps:
        payload["steps"] = int(steps)
    body = _post(provider, "/v1/videos/generations", payload, timeout=timeout)
    items = body.get("data") or []
    if not items:
        raise ProviderError(provider, f"回應沒有資料：{str(body)[:160]}")
    item = items[0]
    url = item.get("url") or ""
    return {"url": (base + url) if url.startswith("/") else url, "meta": item}


def local_wan_health(provider: str = "local-wan") -> dict:
    _gate("free", provider, "", node_kind="local_health")
    try:
        body = _get(provider, "/health", timeout=8)
        return {"ok": True, "state": body}
    except ProviderError as exc:
        return {"ok": False, "error": str(exc)[:200]}


# ---------------------------------------------------------------- 啟動檢查（規格 §3.3）
GATED_EXITS = {
    "chat": ("text",), "image": ("image",), "tts": ("audio",), "video_create": ("video",),
    "video_poll": ("free",), "probe": ("free",), "download": ("free",),
    "local_wan_generate": ("video",), "local_wan_health": ("free",),
}


def verify_provider_gates() -> None:
    """反射驗證每個公開出口都呼叫了 _gate（新出口忘加＝啟動即敗；規格 §3.3，比照 verify_route_declarations）。"""
    import inspect

    for name, kinds in GATED_EXITS.items():
        fn = globals().get(name)
        if fn is None:
            raise RuntimeError(f"providers.{name} 在 GATED_EXITS 但不存在")
        src = inspect.getsource(fn)
        if "_gate(" not in src:
            raise RuntimeError(f"providers.{name} 出口未呼叫 _gate（M4_PREAUTH_SPEC §3.3）")
    if "_PREAUTH_REQUIRED" not in inspect.getsource(comfyui._req):
        raise RuntimeError("comfyui._req 缺第二道 preauth 閘門（M4_PREAUTH_SPEC §3.2）")


# ---------------------------------------------------------------- 自訂 Provider
def custom_add(name: str, base_url: str, api_key: str, scope: str = "cloud", note: str = "") -> dict:
    """新增自訂 Provider：驗證連通（GET /models，失敗 fallback chat READY）→ 存 json＋.env。"""
    from reach_video.config import add_custom_entry, set_provider_config

    base = base_url.strip().rstrip("/")
    if not base.startswith("http"):
        raise ProviderError("custom", "網址格式錯誤，例：https://api.deepseek.com/v1")
    name = name.strip() or f"自訂 {base.split('//')[-1].split('/')[0]}"
    models: list[dict] = []
    probe_err = ""
    headers = {"Authorization": f"Bearer {api_key.strip()}"} if api_key.strip() else {}
    try:
        r = requests.get(base + "/models", headers=headers, timeout=15)
        if r.ok:
            models = [{"id": m.get("id", "?"), "kind": "text", "status": "untested"}
                      for m in (r.json().get("data") or [])][:30]
        else:
            probe_err = f"GET /models → HTTP {r.status_code}"
    except requests.RequestException as exc:
        probe_err = f"連線失敗：{exc.__class__.__name__}"
    pid = add_custom_entry(name, base, scope, models, note=note)
    if api_key.strip():
        set_provider_config(pid, "", api_key)
    test = probe(pid)
    return {"pid": pid, "models": models, "probe_err": probe_err, "probe": test}
