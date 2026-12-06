"""Phase 1 驗收測試（05 §2：P1-01～P1-10）。

測試對象：reach_router.contracts / reach_router.registry.reader / reach_router.registry.snapshot
測試資料：
- tests/reach_router/fixtures/registry_min/            最小合法 Registry（2 skills）
- tests/reach_router/fixtures/registry_corrupt/        損壞 JSON／非物件頂層
- tests/reach_router/fixtures/registry_historical/     R01 歷史 JSON 檔名 stub
- 整合驗證用主 repo 真實 docs/audit/skl05/source/review_decisions.json（唯讀），
  缺檔時自動 skip（契約：測試不得寫入 Repo，也不得假設 cwd）。
"""
import json
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from reach_router.contracts import (  # noqa: E402
    EXPECTED_SCHEMA_VERSION,
    REQUIRED_IO_KEYS,
    REQUIRED_RECORD_FIELDS,
    REQUIRED_SIDE_EFFECT_KEYS,
    SkillRecord,
)
from reach_router.errors import (  # noqa: E402
    E_REGISTRY_CORRUPT,
    E_REGISTRY_HISTORICAL,
    E_REGISTRY_MISSING,
    E_REGISTRY_VERSION_MISMATCH,
    RegistryError,
)
from reach_router.registry.reader import load_registry  # noqa: E402
from reach_router.registry.snapshot import RegistrySnapshot  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
MIN_REGISTRY = FIXTURES / "registry_min"
CORRUPT_REGISTRY = FIXTURES / "registry_corrupt"
HISTORICAL_REGISTRY = FIXTURES / "registry_historical"
MIN_TREE = "ffffffffffffffffffffffffffffffffffffffff"

P1_FIELDS = [
    "media_capability",
    "io_capability",
    "side_effects",
    "verification_status",
    "execution_type",
    "positive_triggers",
    "negative_triggers",
    "scope_limits",
]


def _write_registry(base: Path, data: dict) -> Path:
    """把一份 registry 資料寫進 tmp dir（符合 canonical 相對路徑），回傳 root。"""
    src = base / "source"
    src.mkdir(parents=True, exist_ok=True)
    (src / "review_decisions.json").write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8"
    )
    return base


def _mutated_min(slug: str, mutate) -> Path:
    """載入 registry_min、對指定 slug 施行 mutate、寫入 tmp、回傳 root。"""
    data = json.loads((MIN_REGISTRY / "source" / "review_decisions.json").read_text("utf-8"))
    mutate(data["skills"][slug])
    return _write_registry(Path(tempfile.mkdtemp(prefix="rr_p1_")), data)


class ContractsTest(unittest.TestCase):
    """OD-5-A：contracts.py 宣告 SkillRecord 必填欄位（契約與程式同源）。"""

    def test_expected_constants_are_declared(self):
        # P1-02 的八個欄位必須逐項出現在契約常數中
        for f in P1_FIELDS:
            self.assertIn(f, REQUIRED_RECORD_FIELDS)
        self.assertEqual(EXPECTED_SCHEMA_VERSION, "1.0.0")
        self.assertEqual(set(REQUIRED_IO_KEYS), {"read", "write", "external_api", "project_state"})
        self.assertEqual(set(REQUIRED_SIDE_EFFECT_KEYS), {"paid", "gpu", "unknown"})

    def test_skill_record_is_frozen(self):
        rec = SkillRecord(
            slug="alpha-style",
            category="視覺風格",
            source_path="skill/視覺風格/alpha-style/SKILL.md",
            media_capability="no",
            io_capability={"read": "present", "write": "present",
                           "external_api": "absent", "project_state": "absent"},
            side_effects={"paid": "absent", "gpu": "absent", "unknown": "absent"},
            verification_status="needs_review",
            execution_type="workflow",
            positive_triggers=(),
            negative_triggers=(),
            scope_limits=(),
        )
        with self.assertRaises(Exception):
            rec.slug = "x"  # type: ignore[misc]


class ReaderLoadTest(unittest.TestCase):
    """正常載入（P1-01／P1-02）與 SkillRecord 內容正確性。"""

    def test_load_min_registry_two_records(self):
        snap = load_registry(MIN_REGISTRY, check_head=False)
        self.assertIsInstance(snap, RegistrySnapshot)
        self.assertEqual(set(snap.skills.keys()), {"alpha-style", "beta-clip"})
        self.assertEqual(snap.version.generated_from_commit,
                         "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee")
        self.assertEqual(snap.version.skill_tree, MIN_TREE)

    def test_record_fields_roundtrip(self):
        snap = load_registry(MIN_REGISTRY, check_head=False)
        rec = snap.skills["alpha-style"]
        self.assertEqual(rec.category, "視覺風格")
        self.assertEqual(rec.media_capability, "no")
        self.assertEqual(rec.io_capability["write"], "present")
        self.assertEqual(rec.side_effects["paid"], "absent")
        self.assertEqual(rec.verification_status, "needs_review")
        self.assertEqual(rec.execution_type, "workflow")
        self.assertEqual(len(rec.positive_triggers), 1)
        ev = rec.positive_triggers[0]
        self.assertEqual(ev.source_path, "skill/視覺風格/alpha-style/SKILL.md")
        self.assertEqual(ev.line, 3)
        self.assertEqual(ev.quote, "風格萃取指令")

    def test_record_requires_all_p1_fields(self):
        # P1-02：每個 SkillRecord 皆含八個必填欄位（屬性存在且可讀）
        snap = load_registry(MIN_REGISTRY, check_head=False)
        for slug, rec in snap.skills.items():
            for f in P1_FIELDS:
                self.assertTrue(hasattr(rec, f), f"{slug} missing {f}")


class ReaderFailClosedTest(unittest.TestCase):
    """負向：缺欄位／schema_version 錯誤／檔案不存在（P1-04／P1-05／P1-08，fail-closed）。"""

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(RegistryError) as cm:
                load_registry(Path(td))
            self.assertEqual(cm.exception.error_code, E_REGISTRY_MISSING)

    def test_corrupt_json(self):
        with self.assertRaises(RegistryError) as cm:
            load_registry(CORRUPT_REGISTRY)
        self.assertEqual(cm.exception.error_code, E_REGISTRY_CORRUPT)

    def test_top_level_not_object(self):
        root = Path(tempfile.mkdtemp(prefix="rr_p1_"))
        (root / "source").mkdir()
        (root / "source" / "review_decisions.json").write_text("[1, 2, 3]", encoding="utf-8")
        with self.assertRaises(RegistryError) as cm:
            load_registry(root, check_head=False)
        self.assertEqual(cm.exception.error_code, E_REGISTRY_CORRUPT)

    def test_wrong_schema_version(self):
        root = _mutated_min("alpha-style", lambda r: None)
        p = root / "source" / "review_decisions.json"
        data = json.loads(p.read_text("utf-8"))
        data["schema_version"] = "9.9.9"
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(RegistryError) as cm:
            load_registry(root, check_head=False)
        self.assertEqual(cm.exception.error_code, E_REGISTRY_CORRUPT)

    def test_missing_top_level_key(self):
        data = json.loads((MIN_REGISTRY / "source" / "review_decisions.json").read_text("utf-8"))
        del data["skill_tree"]
        root = _write_registry(Path(tempfile.mkdtemp(prefix="rr_p1_")), data)
        with self.assertRaises(RegistryError) as cm:
            load_registry(root, check_head=False)
        self.assertEqual(cm.exception.error_code, E_REGISTRY_CORRUPT)

    def test_missing_record_field_no_default(self):
        # P1-08：缺必要欄位 → E_REGISTRY_CORRUPT，不得補預設值
        root = _mutated_min("beta-clip", lambda r: r.pop("scope_limits"))
        with self.assertRaises(RegistryError) as cm:
            load_registry(root, check_head=False)
        self.assertEqual(cm.exception.error_code, E_REGISTRY_CORRUPT)

    def test_missing_io_subkey(self):
        root = _mutated_min("alpha-style", lambda r: r["io_capability"].pop("external_api"))
        with self.assertRaises(RegistryError) as cm:
            load_registry(root, check_head=False)
        self.assertEqual(cm.exception.error_code, E_REGISTRY_CORRUPT)

    def test_missing_side_effects_subkey(self):
        root = _mutated_min("alpha-style", lambda r: r["side_effects"].pop("gpu"))
        with self.assertRaises(RegistryError) as cm:
            load_registry(root, check_head=False)
        self.assertEqual(cm.exception.error_code, E_REGISTRY_CORRUPT)

    def test_missing_skills_object(self):
        data = json.loads((MIN_REGISTRY / "source" / "review_decisions.json").read_text("utf-8"))
        del data["skills"]
        root = _write_registry(Path(tempfile.mkdtemp(prefix="rr_p1_")), data)
        with self.assertRaises(RegistryError) as cm:
            load_registry(root, check_head=False)
        self.assertEqual(cm.exception.error_code, E_REGISTRY_CORRUPT)

    def test_non_string_field_value(self):
        root = _mutated_min("alpha-style", lambda r: r.update(media_capability=1))
        with self.assertRaises(RegistryError) as cm:
            load_registry(root, check_head=False)
        self.assertEqual(cm.exception.error_code, E_REGISTRY_CORRUPT)

    def test_malformed_trigger_entry(self):
        def m(r):
            r["positive_triggers"] = [{"source_path": "x", "line": 1}]  # 缺 quote
        root = _mutated_min("beta-clip", m)
        with self.assertRaises(RegistryError) as cm:
            load_registry(root, check_head=False)
        self.assertEqual(cm.exception.error_code, E_REGISTRY_CORRUPT)


class ReaderHistoricalTest(unittest.TestCase):
    """P1-07：R01 歷史 JSON 一律 E_REGISTRY_HISTORICAL（檔名即拒絕，不讀內容）。"""

    def test_historical_filename_rejected(self):
        for name in ("skill_capabilities.json",
                     "skill_triggers.json",
                     "skill_conflicts_verified.json"):
            with self.subTest(name=name):
                with self.assertRaises(RegistryError) as cm:
                    load_registry(HISTORICAL_REGISTRY, filename=name)
                self.assertEqual(cm.exception.error_code, E_REGISTRY_HISTORICAL)

    def test_canonical_name_not_in_historical_set(self):
        from reach_router.registry.reader import HISTORICAL_SET
        self.assertNotIn("review_decisions.json", HISTORICAL_SET)
        self.assertEqual(HISTORICAL_SET,
                         frozenset({"skill_capabilities.json",
                                    "skill_triggers.json",
                                    "skill_conflicts_verified.json"}))

    def test_skill_schema_json_not_accepted_as_input(self):
        # 必做#5／README:34-36：skill_schema.json 不得作為 Reader 輸入（即使內容合法）
        with self.assertRaises(RegistryError) as cm:
            load_registry(CORRUPT_REGISTRY, filename="skill_schema.json")
        self.assertEqual(cm.exception.error_code, E_REGISTRY_CORRUPT)

    def test_reader_ignores_sibling_historical_files(self):
        # registry_root 同時擺了歷史檔 → 只讀 canonical，不應誤觸發
        root = Path(tempfile.mkdtemp(prefix="rr_p1_"))
        (root / "skill_capabilities.json").write_text("{}", encoding="utf-8")
        _write_registry(root, json.loads(
            (MIN_REGISTRY / "source" / "review_decisions.json").read_text("utf-8")))
        snap = load_registry(root, check_head=False)
        self.assertEqual(len(snap.skills), 2)


class VersionCheckTest(unittest.TestCase):
    """P1-06：skill_tree 為版本一致性唯一判準（OD-1）。"""

    def _with_head(self, tree: str):
        return unittest.mock.patch(
            "reach_router.registry.reader.head_skill_tree", return_value=tree)

    def test_matching_tree_passes(self):
        with self._with_head(MIN_TREE):
            snap = load_registry(MIN_REGISTRY)
        self.assertEqual(snap.version.skill_tree, MIN_TREE)

    def test_mismatched_tree_rejected(self):
        with self._with_head("0" * 40):
            with self.assertRaises(RegistryError) as cm:
                load_registry(MIN_REGISTRY)
        self.assertEqual(cm.exception.error_code, E_REGISTRY_VERSION_MISMATCH)

    def test_generated_from_commit_not_compared_to_head(self):
        # R-01／OD-1：generated_from_commit 只溯源；與 HEAD 不同不阻擋
        with self._with_head(MIN_TREE):
            snap = load_registry(MIN_REGISTRY)  # commit eeee… ≠ ffff… tree，仍通過
        self.assertEqual(snap.version.generated_from_commit,
                         "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee")


class SnapshotCacheTest(unittest.TestCase):
    """P1-09：快取 key = (generated_from_commit, skill_tree)；改變 tree → 重建。"""

    def test_same_key_hits_cache(self):
        cache = {}
        s1 = load_registry(MIN_REGISTRY, cache=cache, check_head=False)
        s2 = load_registry(MIN_REGISTRY, cache=cache, check_head=False)
        self.assertIs(s1, s2)

    def test_tree_change_rebuilds(self):
        cache = {}
        s1 = load_registry(MIN_REGISTRY, cache=cache, check_head=False)
        self.assertEqual(cache[("eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee", MIN_TREE)], s1)
        # 同 commit、不同 tree → key 不符 → 重建（新 entry）
        other = _mutated_min("alpha-style", lambda r: None)
        p = other / "source" / "review_decisions.json"
        data = json.loads(p.read_text("utf-8"))
        data["skill_tree"] = "1" * 40
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        s2 = load_registry(other, cache=cache, check_head=False)
        self.assertIsNot(s1, s2)
        self.assertEqual(len(cache), 2)


class RealRegistryIntegrationTest(unittest.TestCase):
    """整合：真實 canonical Registry 297 筆全載入（P1-01／P1-02）＋ slug↔正文對應（P1-03）。"""

    @classmethod
    def setUpClass(cls):
        real = ROOT / "docs" / "audit" / "skl05"
        if not (real / "source" / "review_decisions.json").exists():
            raise unittest.SkipTest("主 repo 真實 registry 不存在（乾淨 checkout）")
        cls.real_root = real
        cls.snap = load_registry(real)  # 單次載入；HEAD:skill 已驗證

    def test_load_real_registry_297(self):
        self.assertEqual(len(self.snap.skills), 297)

    def test_real_records_have_p1_fields(self):
        for slug, rec in self.snap.skills.items():
            for f in P1_FIELDS:
                self.assertTrue(hasattr(rec, f), f"{slug} missing {f}")

    def test_real_slug_to_skillmd_mapping(self):
        # P1-03：297 個 slug 皆能找到 skill/<category>/<slug>/SKILL.md
        missing = []
        for slug, rec in self.snap.skills.items():
            p = ROOT / "skill" / rec.category / slug / "SKILL.md"
            if not p.exists():
                missing.append((slug, rec.source_path))
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
