"""reach_router 資料契約（OD-5-A：Reader 自定契約，不依賴任何外部 JSON Schema 檔）。

依 docs/audit/skl05/README.md:34-36，`skill_schema.json` 等 4 檔**不得**作為
Router 輸入或驗證依據；本模組即為 canonical `review_decisions.json` 的唯一
Schema 來源（契約與程式同源）。
"""

from __future__ import annotations

from dataclasses import dataclass, field

__all__ = [
    "EXPECTED_SCHEMA_VERSION",
    "REQUIRED_RECORD_FIELDS",
    "REQUIRED_IO_KEYS",
    "REQUIRED_SIDE_EFFECT_KEYS",
    "ServiceRef",
    "SkillRecord",
    "RegistryVersion",
]

# canonical Registry 的 schema 版本鍵（review_decisions.json.schema_version）
EXPECTED_SCHEMA_VERSION = "1.0.0"

# SkillRecord 必填欄位（05 §2 P1-02 八欄位）
REQUIRED_RECORD_FIELDS: frozenset[str] = frozenset({
    "media_capability",
    "io_capability",
    "side_effects",
    "verification_status",
    "execution_type",
    "positive_triggers",
    "negative_triggers",
    "scope_limits",
})

# io_capability 必填子鍵（canonical 實測：297 筆皆有）
REQUIRED_IO_KEYS: frozenset[str] = frozenset({
    "read",
    "write",
    "external_api",
    "project_state",
})

# side_effects 必填子鍵（canonical 實測：297 筆皆有）
REQUIRED_SIDE_EFFECT_KEYS: frozenset[str] = frozenset({
    "paid",
    "gpu",
    "unknown",
})


@dataclass(frozen=True)
class ServiceRef:
    """逐行原文證據引用（回指 review_decisions.json 內的 source_path/line/quote）。"""

    source_path: str
    line: int
    quote: str


@dataclass(frozen=True)
class SkillRecord:
    """單一 Skill 的 Registry 記錄（唯讀視圖）。

    必填欄位缺漏時 Reader 回 E_REGISTRY_CORRUPT（fail-closed，不補預設值）。
    """

    slug: str
    category: str
    source_path: str
    media_capability: str
    io_capability: dict[str, str]
    side_effects: dict[str, str]
    verification_status: str
    execution_type: str
    positive_triggers: tuple[ServiceRef, ...] = ()
    negative_triggers: tuple[ServiceRef, ...] = ()
    scope_limits: tuple[ServiceRef, ...] = ()
    raw: dict = field(default_factory=dict, compare=False, repr=False)


@dataclass(frozen=True)
class RegistryVersion:
    """Registry 版本識別。

    版本一致性判準（OD-1，寫入 docstring 以供追溯）：
    - **以 skill_tree 為唯一判準**：skill_tree 必須等於當下 `git rev-parse HEAD:skill`，
      不符即 E_REGISTRY_VERSION_MISMATCH（fail-closed）。
    - generated_from_commit 僅作溯源記錄（Registry 產出時的 commit，現值 4d003af），
      **不做**與現行 HEAD 的相等比較——契約不要求兩者一致（06 風險 R-01）。
    """

    generated_from_commit: str
    skill_tree: str
