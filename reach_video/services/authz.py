"""授權唯一入口（MCP_SERVER.md §5.1）：allowlist ∩ workspace.authorize()。

有效權限 = Token allowlist ∩ 即時成員資格 ∩ 角色動作；任一不成立即拒絕。
Cookie 請求的 principal 由 g.user 建立、allowlist 為 None（行為與現況相同）。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet, Optional

from reach_video import workspace


@dataclass(frozen=True)
class Principal:
    user_id: Optional[int]
    token_id: Optional[str] = None
    scopes: Optional[FrozenSet[str]] = None
    workspace_allowlist: Optional[FrozenSet[str]] = None


def principal_from_user(user: Optional[dict]) -> Principal:
    """Cookie 請求：由 g.user 建立，allowlist 為 None（M2 才由 Token 建立 allowlist）。"""
    return Principal(user_id=(user or {}).get("id"))


def authorize(principal: Principal, action: str, workspace_id: Optional[str]) -> None:
    """allowlist ∩ workspace.authorize()。

    - allowlist 非 None 且不含 workspace_id → 404（與非成員同語意，I4）。
    - 否則走 workspace.authorize（即時成員與角色）。
    """
    if principal.workspace_allowlist is not None and workspace_id not in principal.workspace_allowlist:
        raise workspace.not_found()
    workspace.authorize(action, workspace_id, principal.user_id)
