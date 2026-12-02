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
