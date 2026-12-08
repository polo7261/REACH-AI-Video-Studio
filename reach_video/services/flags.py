"""Feature flags（M3；MIGRATION_PLAN.md §4）。

env 開關、寬鬆布林解析（1/true/on/yes = on，其餘 off）。新增 flag 一律在此聲明，
避免散落 os.environ.get。預設：
- DIRECTOR_V3=false（M3 驗收後社長裁定改 on）
- DIRECTOR_LEGACY_WRITE=true（M3 驗收後 off——Legacy 對話唯讀）
- MCP_REMOTE=true（M2 已驗收；保留開關作 rollback）
"""
from __future__ import annotations

import os

_TRUTHY = frozenset({"1", "true", "on", "yes"})


def _get(name: str, default: str) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default.lower() in _TRUTHY
    return raw.strip().lower() in _TRUTHY


def director_v3() -> bool:
    return _get("DIRECTOR_V3", "false")


def legacy_write() -> bool:
    return _get("DIRECTOR_LEGACY_WRITE", "true")


def mcp_remote() -> bool:
    return _get("MCP_REMOTE", "true")


# ---- M4 預授權（M4_PREAUTH_SPEC.md §2.5；P1a） ----

def reach_env() -> str:
    """REACH_ENV → APP_ENV → 'prod'（fail-closed；規格 §2.5／R11）。production 視同 prod。"""
    for name in ("REACH_ENV", "APP_ENV"):
        raw = (os.environ.get(name) or "").strip().lower()
        if raw:
            return "prod" if raw in ("prod", "production") else raw
    return "prod"


def gen_preauth_mode() -> str:
    """GEN_PREAUTH_MODE：shadow（預設，只記錄不擋）／enforce（428/429）／off（完全略過）。

    off 僅允許 REACH_ENV != prod（prod 啟動檢查拒絕，比照 D16a）——本函式不驗證，
    驗證在 services.preauth.verify_startup()。
    """
    raw = (os.environ.get("GEN_PREAUTH_MODE") or "").strip().lower()
    return raw if raw in ("shadow", "enforce", "off") else "shadow"


def preauth_bypass() -> bool:
    """PREAUTH_BYPASS=1：略過閘門但每次記錄；僅 REACH_ENV != prod 生效（每次記錄，§2.5）。"""
    return _get("PREAUTH_BYPASS", "false") and reach_env() != "prod"
