"""A. Canonical Registry Reader（01 §2.A、02 §5）。

唯讀載入 `docs/audit/skl05/source/review_decisions.json` → SkillRecord。

契約重點：
1. **只讀 canonical**：`review_decisions.json` 一個檔。**不讀** `skill_schema.json`、
   `skill_capabilities.json`、`skill_triggers.json`、`skill_conflicts_verified.json`
   （docs/audit/skl05/README.md:34-36；`generated/` 統計檔亦不讀）。
2. **檔名即拒絕**：請求路徑指向 R01 歷史 JSON（HISTORICAL_SET）→
   `E_REGISTRY_HISTORICAL`，不解析內容。
3. **fail-closed**：schema_version ≠ "1.0.0"、必填欄位缺漏、型別不符 →
   `E_REGISTRY_CORRUPT`；**不補預設值**。檔案不存在 → `E_REGISTRY_MISSING`。
4. **版本一致性（OD-1）**：以 `skill_tree` 為唯一判準——registry 的 skill_tree
   必須等於當下 `git rev-parse HEAD:skill`，不符 → `E_REGISTRY_VERSION_MISMATCH`。
   `generated_from_commit` 僅作溯源，不與 HEAD 比較（06 風險 R-01）。
5. **快取（P1-09）**：key = `(generated_from_commit, skill_tree)`；同 key 回同
   snapshot 物件，tree 改變 → key 不符 → 重建。
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from reach_router.contracts import (
    EXPECTED_SCHEMA_VERSION,
    REQUIRED_IO_KEYS,
    REQUIRED_RECORD_FIELDS,
    REQUIRED_SIDE_EFFECT_KEYS,
    RegistryVersion,
    ServiceRef,
    SkillRecord,
)
from reach_router.errors import (
    E_REGISTRY_CORRUPT,
    E_REGISTRY_HISTORICAL,
    E_REGISTRY_MISSING,
    E_REGISTRY_VERSION_MISMATCH,
    RegistryError,
)
from reach_router.registry.snapshot import RegistrySnapshot

__all__ = ["HISTORICAL_SET", "CANONICAL_FILENAME", "head_skill_tree", "load_registry"]

# R01 歷史 JSON——誤指向時一律 E_REGISTRY_HISTORICAL（見各 .meta.md）
HISTORICAL_SET: frozenset[str] = frozenset({
    "skill_capabilities.json",
    "skill_triggers.json",
    "skill_conflicts_verified.json",
})

CANONICAL_FILENAME = "review_decisions.json"


def head_skill_tree(repo_root: Path) -> str:
    """回 `git rev-parse HEAD:skill`（版本一致性唯一判準，OD-1）。

    獨立函式是為了讓測試可 patch（不假設每個呼叫環境都有 git）。
    """
    out = subprocess.run(
        ["git", "rev-parse", "HEAD:skill"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=True,
    )
    return out.stdout.strip()


def _fail(code: str, detail: str) -> None:
    raise RegistryError(code, detail)


def _check(condition: object, code: str, detail: str) -> None:
    if not condition:
        _fail(code, detail)


def _parse_refs(value: object, where: str) -> tuple[ServiceRef, ...]:
    _check(isinstance(value, list), E_REGISTRY_CORRUPT, f"{where} 必須是 list")
    refs = []
    for i, item in enumerate(value):
        _check(isinstance(item, dict), E_REGISTRY_CORRUPT, f"{where}[{i}] 必須是物件")
        for k in ("source_path", "line", "quote"):
            _check(k in item, E_REGISTRY_CORRUPT, f"{where}[{i}] 缺 {k}")
        _check(isinstance(item["source_path"], str) and item["source_path"].strip() != "",
               E_REGISTRY_CORRUPT, f"{where}[{i}].source_path 必須是非空字串")
        _check(isinstance(item["line"], int) and not isinstance(item["line"], bool)
               and item["line"] >= 1,
               E_REGISTRY_CORRUPT, f"{where}[{i}].line 必須是正整數")
        _check(isinstance(item["quote"], str),
               E_REGISTRY_CORRUPT, f"{where}[{i}].quote 必須是字串")
        refs.append(ServiceRef(item["source_path"], item["line"], item["quote"]))
    return tuple(refs)


def _build_record(slug: str, entry: object) -> SkillRecord:
    where = f"skills[{slug!r}]"
    _check(isinstance(slug, str) and slug.strip() != "",
           E_REGISTRY_CORRUPT, f"skill slug 必須是非空字串（得 {slug!r}）")
    _check(isinstance(entry, dict), E_REGISTRY_CORRUPT, f"{where} 必須是物件")

    # P1-08：必填欄位逐項檢查，缺漏即拒絕（不補預設值）
    for f in sorted(REQUIRED_RECORD_FIELDS):
        _check(f in entry, E_REGISTRY_CORRUPT, f"{where} 缺必要欄位 {f}")

    _check(isinstance(entry["media_capability"], str) and entry["media_capability"] != "",
           E_REGISTRY_CORRUPT, f"{where}.media_capability 必須是非空字串")
    _check(isinstance(entry["verification_status"], str) and entry["verification_status"] != "",
           E_REGISTRY_CORRUPT, f"{where}.verification_status 必須是非空字串")
    _check(isinstance(entry["execution_type"], str) and entry["execution_type"] != "",
           E_REGISTRY_CORRUPT, f"{where}.execution_type 必須是非空字串")

    for name, required_keys in (
        ("io_capability", REQUIRED_IO_KEYS),
        ("side_effects", REQUIRED_SIDE_EFFECT_KEYS),
    ):
        sub = entry[name]
        _check(isinstance(sub, dict), E_REGISTRY_CORRUPT, f"{where}.{name} 必須是物件")
        for k in sorted(required_keys):
            _check(k in sub, E_REGISTRY_CORRUPT, f"{where}.{name} 缺子鍵 {k}")
            _check(isinstance(sub[k], str) and sub[k] != "",
                   E_REGISTRY_CORRUPT, f"{where}.{name}.{k} 必須是非空字串")

    return SkillRecord(
        slug=slug,
        category=entry.get("category") if isinstance(entry.get("category"), str) else "",
        source_path=entry.get("source_path") if isinstance(entry.get("source_path"), str) else "",
        media_capability=entry["media_capability"],
        io_capability=dict(entry["io_capability"]),
        side_effects=dict(entry["side_effects"]),
        verification_status=entry["verification_status"],
        execution_type=entry["execution_type"],
        positive_triggers=_parse_refs(entry["positive_triggers"], f"{where}.positive_triggers"),
        negative_triggers=_parse_refs(entry["negative_triggers"], f"{where}.negative_triggers"),
        scope_limits=_parse_refs(entry["scope_limits"], f"{where}.scope_limits"),
        raw=entry,
    )


def _load_raw(registry_root: Path, filename: str) -> dict:
    if filename in HISTORICAL_SET:  # P1-07：檔名即拒絕，不解析內容
        _fail(E_REGISTRY_HISTORICAL, f"{filename} 屬 R01 歷史 JSON，不得作為 Router 輸入")
    _check(filename == CANONICAL_FILENAME, E_REGISTRY_CORRUPT,
           f"僅接受 {CANONICAL_FILENAME}（得 {filename}）；"
           "skill_schema.json 等 4 檔依 README:34-36 不得作為輸入")
    path = registry_root / "source" / filename
    if not path.is_file():
        _fail(E_REGISTRY_MISSING, f"{path} 不存在")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (json.JSONDecodeError, OSError, UnicodeDecodeError) as exc:
        _fail(E_REGISTRY_CORRUPT, f"JSON 解析失敗：{exc}")
    _check(isinstance(data, dict), E_REGISTRY_CORRUPT, "頂層必須是 JSON 物件")
    return data


def _validate_version(data: dict) -> RegistryVersion:
    _check(data.get("schema_version") == EXPECTED_SCHEMA_VERSION,
           E_REGISTRY_CORRUPT,
           f"schema_version 必須是 {EXPECTED_SCHEMA_VERSION!r}（得 {data.get('schema_version')!r}）")
    commit = data.get("generated_from_commit")
    tree = data.get("skill_tree")
    for name, value in (("generated_from_commit", commit), ("skill_tree", tree)):
        _check(isinstance(value, str) and len(value) == 40, E_REGISTRY_CORRUPT,
               f"{name} 必須是 40 字元 commit hash（得 {value!r}）")
    return RegistryVersion(commit, tree)


def _check_tree_matches_head(registry_root: Path, version: RegistryVersion) -> None:
    try:
        head_tree = head_skill_tree(registry_root)
    except (OSError, subprocess.CalledProcessError) as exc:
        _fail(E_REGISTRY_VERSION_MISMATCH, f"無法取得 HEAD:skill：{exc}")
    if head_tree != version.skill_tree:  # OD-1：唯一判準
        _fail(E_REGISTRY_VERSION_MISMATCH,
              f"skill_tree 不符：registry={version.skill_tree} HEAD:skill={head_tree}")


def load_registry(
    registry_root: Path,
    *,
    filename: str = CANONICAL_FILENAME,
    cache: dict | None = None,
    check_head: bool = True,
) -> "RegistrySnapshot":
    """載入 canonical Registry → RegistrySnapshot（唯讀、fail-closed）。

    Args:
        registry_root: registry 根目錄（canonical 相對路徑 source/review_decisions.json）。
        filename: 僅接受 review_decisions.json；HISTORICAL_SET 檔名一律拒絕。
        cache: 選用快取 dict；key = (generated_from_commit, skill_tree)（P1-09）。
            同 key 回同一 snapshot 物件；tree 改變 → key 不符 → 重建。
        check_head: False 時跳過 HEAD:skill 比對（僅供測試；正式路徑恆為 True）。
    """
    data = _load_raw(registry_root, filename)
    version = _validate_version(data)
    if check_head:
        _check_tree_matches_head(registry_root, version)

    # P1-09：快取 key = (generated_from_commit, skill_tree)；check_head=True 時
    # tree 已驗證等於 HEAD:skill，故 key 命中即代表 Registry 版本未變。
    if cache is not None:
        key = (version.generated_from_commit, version.skill_tree)
        cached = cache.get(key)
        if cached is not None:
            return cached

    skills: dict[str, SkillRecord] = {}
    raw_skills = data.get("skills")
    _check(isinstance(raw_skills, dict), E_REGISTRY_CORRUPT, "skills 必須是物件（slug → record）")
    for slug, entry in raw_skills.items():
        skills[slug] = _build_record(slug, entry)

    snapshot = RegistrySnapshot(
        version=version,
        skills=skills,
        edges=_as_list(data, "edges"),
        conflicts=_as_list(data, "conflicts"),
    )
    if cache is not None:
        cache[(version.generated_from_commit, version.skill_tree)] = snapshot
    return snapshot


def _as_list(data: dict, key: str) -> list:
    value = data.get(key)
    return list(value) if isinstance(value, list) else []
