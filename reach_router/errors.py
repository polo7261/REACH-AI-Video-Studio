"""reach_router 錯誤碼（02 §4）。

Phase 1 只定義 Registry 相關錯誤碼；Router 決策錯誤碼（E_INVALID_REQUEST 等）於 Phase 2 加入。
"""

from __future__ import annotations

__all__ = [
    "E_REGISTRY_MISSING",
    "E_REGISTRY_CORRUPT",
    "E_REGISTRY_VERSION_MISMATCH",
    "E_REGISTRY_HISTORICAL",
    "RegistryError",
]

# canonical Registry 不存在
E_REGISTRY_MISSING = "E_REGISTRY_MISSING"
# JSON 損壞／Schema 不符（缺必要欄位、型別錯誤等）
E_REGISTRY_CORRUPT = "E_REGISTRY_CORRUPT"
# skill_tree 與現行 HEAD:skill 不符（版本一致性唯一判準，OD-1）
E_REGISTRY_VERSION_MISMATCH = "E_REGISTRY_VERSION_MISMATCH"
# 誤指向 R01 歷史 JSON（skill_capabilities／triggers／conflicts_verified）
E_REGISTRY_HISTORICAL = "E_REGISTRY_HISTORICAL"


class RegistryError(Exception):
    """Registry 載入失敗（fail-closed，不提供任何候選）。

    Attributes:
        error_code: 穩定錯誤碼（上表四值之一）。
        detail: 人類可讀的失敗細節（不應含 Skill 正文）。
    """

    def __init__(self, error_code: str, detail: str = "") -> None:
        super().__init__(f"{error_code}: {detail}" if detail else error_code)
        self.error_code = error_code
        self.detail = detail
