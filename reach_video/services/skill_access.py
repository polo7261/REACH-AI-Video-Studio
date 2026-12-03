"""SKL-02：Skill 內容檢視權限（授權不明的 Skill 不讓一般成員看到／取得全文）。

- 管理員（admin／owner）：一律可看。
- 一般成員：只有 meta.json 標 ``"content_access": "all"`` 的 Skill 可看全文
  （REACH 自有或已確認開源授權者）；其餘只看得到名稱、說明、封面，仍可在 AI 導演中掛用。
- ``REACH_SKILL_CONTENT=all``：全站放行（回到舊行為）。
- 本機免登入開發模式：放行。
"""
from __future__ import annotations

import os

from reach_video.iam import http as iam_http

RESTRICTED_MESSAGE = "此 Skill 授權未確認，內容僅管理員可檢視；仍可在 AI 導演中選用"


def content_open(meta: dict | None) -> bool:
    return str((meta or {}).get("content_access") or "").strip().lower() == "all"


def can_view(user: dict | None, meta: dict | None) -> bool:
    if os.environ.get("REACH_SKILL_CONTENT", "admin").strip().lower() == "all":
        return True
    if content_open(meta):
        return True
    if iam_http._dev_anonymous():
        return True
    return iam_http._is_admin(user)
