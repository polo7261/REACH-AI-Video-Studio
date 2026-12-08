"""M4：Provider 錯誤分類（額度不足 vs 一般錯誤）。

單機版：使用者自行向 Provider 購買額度；系統不需預授權，但要能明確告知「額度不足，請儲值」。
本模組只做分類，不改 Registry（Skill Router 已凍結；見 docs/architecture/M4_QUOTA_ALERT_SPEC.md）。

判定順序：結構化欄位優先（HTTP status、`error.code`/`error.type`、MiniMax `base_resp.status_code`），
最後才退回關鍵字（沿用 providers._quota_like 的字串集合，作為既有行為的相容後備）。

Q2 裁決：沒有官方錯誤碼文件 → 三家雲端（MiniMax／火山／阿里）的結構化碼放在
`data/quota_codes.json`（可設定）；檔案不存在時用內建預設表，命中時標 `untested=True`。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

QUOTA_EXHAUSTED = "quota_exhausted"     # 額度用盡 → UI「額度不足，請儲值」
NOT_PROVISIONED = "not_provisioned"     # 未開通／套餐不含／會員限制 → UI「未開通」，不講儲值
RATE_LIMITED = "rate_limited"           # 限流 → 稍後重試
OTHER = "other"

# 錯誤碼對照表（Q2：無官方文件，先以可設定表實作；命中之碼標「未實測」）
DEFAULT_CODES: dict[str, list[str]] = {
    "quota": [
        "insufficient_quota",            # OpenAI 相容慣例（阿里 MaaS／自訂）
        "allocation_quota_exhausted",    # 阿里 DashScope 風格
        "quota_exceeded",
        "insufficient_balance",
        "balance_not_enough",
        "insufficient_funds",
    ],
    "not_provisioned": [
        "ModelNotOpen",                  # 火山 Ark：未在控制台開通
        "UnsupportedModel",              # 火山 Ark：模型不支援／套餐不含
        "COMMERCIAL_BLOCKED",            # LibTV：會員限制
        "member_only_model",             # LibTV
        "model_not_found",
        "access_denied_model",
    ],
    "rate_limited": [
        "rate_limit_exceeded",
        "RateLimitExceeded",
        "Throttling",
        "too_many_requests",
    ],
}

# MiniMax 的額度／限流 `base_resp.status_code`（Q2：值未經官方文件確認，預設留空 → 只看關鍵字）
DEFAULT_MINIMAX_STATUS_CODES: dict[str, list[int]] = {"quota": [], "rate_limited": []}

# 關鍵字後備（與 providers._quota_like 同一組＋擴充；僅在結構化欄位無法判定時使用）
_QUOTA_KEYWORDS = ("quota", "額度", "余额", "餘額", "balance", "insufficient", "insufficient_quota")
_NOT_PROV_KEYWORDS = ("modelnotopen", "unsupportedmodel", "commercial_blocked", "member_only",
                      "未開通", "需開通", "套餐", "not open", "not activated")
_RATE_KEYWORDS = ("rate limit", "rate_limit", "too many requests", "限流", "頻繁")


def _data_dir() -> Path:
    """延遲解析資料目錄（測試以 REACH_DATA_DIR 指向暫存目錄）。

    不 import reach_video.config：config 會 import 本模組（mark_model 分類），反向匯入會循環。
    """
    root = Path(__file__).resolve().parents[1]
    return Path(os.environ.get("REACH_DATA_DIR") or root / "data").expanduser().resolve()


def _codes_path() -> Path:
    return _data_dir() / "quota_codes.json"


def example_codes_path() -> Path:
    """版控內的範例對照表（repo/config/quota_codes.example.json）；data/quota_codes.json 不存在時當預設。"""
    return Path(__file__).resolve().parents[1] / "config" / "quota_codes.example.json"


def _load_json(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return raw if isinstance(raw, dict) else None


def _table() -> tuple[dict[str, list[str]], dict[str, list[int]]]:
    """錯誤碼對照表（Q2：無官方文件 → 可設定）。

    優先序：data/quota_codes.json → config/quota_codes.example.json → 內建 DEFAULT_CODES。
    以 union 合併（兩檔皆不存在時只剩內建預設，再落到 classify 的關鍵字後備）。
    """
    codes = {k: list(v) for k, v in DEFAULT_CODES.items()}
    minimax = {k: list(v) for k, v in DEFAULT_MINIMAX_STATUS_CODES.items()}
    for path in (_codes_path(), example_codes_path()):
        raw = _load_json(path)
        if raw is None:
            continue
        if isinstance(raw, dict):
            for group in ("quota", "not_provisioned", "rate_limited"):
                extra = raw.get(group)
                if isinstance(extra, list):
                    for c in extra:
                        if isinstance(c, str) and c and c not in codes[group]:
                            codes[group].append(c)
            mm = raw.get("minimax_status_code")
            if isinstance(mm, dict):
                for group in ("quota", "rate_limited"):
                    extra = mm.get(group)
                    if isinstance(extra, list):
                        for c in extra:
                            try:
                                c = int(c)
                            except (TypeError, ValueError):
                                continue
                            if c not in minimax[group]:
                                minimax[group].append(c)
    return codes, minimax


def _text_of(exc: Any) -> str:
    """文字後備來源：例外訊息＋結構化 status_msg／status（MiniMax 的 base_resp 常把額度寫在 status_msg）。"""
    parts = [str(exc or "")]
    meta = getattr(exc, "meta", None) or {}
    for k in ("status_msg", "status", "message"):
        v = meta.get(k)
        if v:
            parts.append(str(v))
    return " ".join(parts).lower()


def _code_text(exc: Any) -> str:
    """找結構化錯誤碼：`exc.meta`（type/code）優先，其次 `exc.code`（僅字串型）。"""
    parts: list[str] = []
    meta = getattr(exc, "meta", None) or {}
    for k in ("type", "code", "status_code", "status_msg"):
        v = meta.get(k)
        if v is not None:
            parts.append(str(v))
    code = getattr(exc, "code", None)
    if isinstance(code, str):
        parts.append(code)
    return " / ".join(parts)


def classify(exc: Any) -> str:
    """ProviderError（或任何帶 code/meta 的例外）→ 四類之一。"""
    codes, minimax = _table()
    http = getattr(exc, "code", None)
    meta = getattr(exc, "meta", None) or {}
    status = http if isinstance(http, int) else meta.get("http_status")

    # 1) HTTP 402：額度不足（OpenAI 相容／阿里）
    if status == 402:
        return QUOTA_EXHAUSTED

    # 2) 結構化錯誤碼（type/code/base_resp）——比對不到時才退回關鍵字
    code_text = _code_text(exc).lower()
    if code_text:
        for c in codes["not_provisioned"]:
            if c.lower() in code_text:
                return NOT_PROVISIONED
        for c in codes["quota"]:
            if c.lower() in code_text:
                return QUOTA_EXHAUSTED
        for c in codes["rate_limited"]:
            if c.lower() in code_text:
                return RATE_LIMITED

    # 3) MiniMax base_resp.status_code（數值）：先查可設定表，未配置 → 落到關鍵字
    raw_code = meta.get("status_code", http)
    if isinstance(raw_code, int):
        if raw_code in minimax["quota"]:
            return QUOTA_EXHAUSTED
        if raw_code in minimax["rate_limited"]:
            return RATE_LIMITED

    # 4) 關鍵字後備（沿用 _quota_like 的概念，擴充「未開通／限流」）
    low = _text_of(exc)
    if any(k in low for k in _NOT_PROV_KEYWORDS):
        return NOT_PROVISIONED
    if any(k in low for k in _QUOTA_KEYWORDS):
        # 429 但沒有結構化額度碼 → 多半是限流；有額度字樣 → 額度
        if status == 429 and not any(k in low for k in ("quota", "額度", "余额", "餘額", "balance")):
            return RATE_LIMITED
        return QUOTA_EXHAUSTED
    if any(k in low for k in _RATE_KEYWORDS):
        return RATE_LIMITED
    return OTHER


def classify_message(msg: str, status: int | None = None) -> str:
    """video_poll 等只拿得到失敗字串的場合（分類規則與 classify() 的文字後備一致）。"""
    codes, _minimax = _table()
    low = str(msg or "").lower()
    if status == 402:
        return QUOTA_EXHAUSTED
    for c in codes["not_provisioned"]:
        if c.lower() in low:
            return NOT_PROVISIONED
    for c in codes["quota"]:
        if c.lower() in low:
            return QUOTA_EXHAUSTED
    if any(k in low for k in _NOT_PROV_KEYWORDS):
        return NOT_PROVISIONED
    if any(k in low for k in _QUOTA_KEYWORDS):
        return QUOTA_EXHAUSTED
    if any(k in low for k in _RATE_KEYWORDS):
        return RATE_LIMITED
    return OTHER


# 前端／API 顯示（裁決 Q1：只在此層區分；不改 Registry）
LABELS: dict[str, str] = {
    QUOTA_EXHAUSTED: "額度不足，請儲值",
    NOT_PROVISIONED: "未開通／套餐不含",
    RATE_LIMITED: "請求過於頻繁，請稍後重試",
    OTHER: "",
}

HTTP_STATUS: dict[str, int] = {
    QUOTA_EXHAUSTED: 402,
    NOT_PROVISIONED: 422,
    RATE_LIMITED: 429,
}


def user_message(kind: str, provider: str, model: str) -> str:
    """使用者可見訊息：一律「{model} 模型…」；不回傳原始 Provider 錯誤。"""
    if kind == QUOTA_EXHAUSTED:
        return f"{model} 模型額度不足，請儲值"
    if kind == NOT_PROVISIONED:
        return f"{model} 模型未開通（請在 Provider 控制台開通或改用其他模型）"
    if kind == RATE_LIMITED:
        return f"{model} 模型請求過於頻繁，請稍後重試"
    return ""


def error_payload(exc: Any, provider: str, model: str) -> dict | None:
    """額度／未開通／限流類 → 統一回應 body；一般錯誤回 None（呼叫端維持原 502）。"""
    kind = classify(exc)
    if kind == OTHER:
        return None
    return {
        "error": user_message(kind, provider, model),
        "code": kind,
        "provider": provider,
        "model": model,
    }
