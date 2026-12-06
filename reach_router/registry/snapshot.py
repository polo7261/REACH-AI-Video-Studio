"""RegistrySnapshot — 載入結果的唯讀容器（01 §2.A）。"""

from __future__ import annotations

from dataclasses import dataclass, field

from reach_router.contracts import RegistryVersion, SkillRecord

__all__ = ["RegistrySnapshot"]


@dataclass(frozen=True)
class RegistrySnapshot:
    """canonical Registry 的載入快照。

    version 一致性已由 Reader 依 OD-1 驗證（skill_tree == HEAD:skill）。
    Phase 2 元件只讀取本物件，不得自行重讀 JSON。
    """

    version: RegistryVersion
    skills: dict[str, SkillRecord]
    edges: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)

    @property
    def skill_tree(self) -> str:
        return self.version.skill_tree

    @property
    def generated_from_commit(self) -> str:
        return self.version.generated_from_commit
