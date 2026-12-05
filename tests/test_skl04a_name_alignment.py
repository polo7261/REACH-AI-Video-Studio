"""SKL-04A：frontmatter name 對齊目錄名（slug），原始名保留於 metadata.legacy_name。

驗收（裁決 SKL-04A）：
- 名稱不一致降至 0（讀真實 skill/ 樹；297 個 SKILL.md）
- 原始名稱保留率 100%（28 筆全部可在 metadata.legacy_name 找回）
- Skill 目錄數維持 297
- 正文（fm 閉欄之後）與 meta.json 不得因本輪變更而改動
- 映射表 docs/audit/skl04a_name_map.json 與現況一致（sha256 可驗）

環境：純檔案層，不需 DB、不啟 server。
"""
import hashlib
import json
import re
import subprocess
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = ROOT / "skill"
MAP_PATH = ROOT / "docs" / "audit" / "skl04a_name_map.json"

# SKL-04A 的 commit（映射表 sha256_after 的快照基準）。
# 不可用 HEAD 或 HEAD~N——它們會隨後續 commit 移動。
# SKL-04E 之後：正文可比對 HEAD（brand 適配前的最新 commit）。
SKL04A_COMMIT = "fce32a1"
SKL04E_BASE_COMMIT = "08bdb6f"  # SKL-04E 品牌適配前的基準

# 與 app.py::_parse_frontmatter 同一條 regex
FM_RE = re.compile(r"^---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", re.S)
EXPECTED_DIRS = 297


def parse(path: Path):
    """回傳 (frontmatter dict 或 None, fm 閉欄後的正文)。"""
    text = path.read_text(encoding="utf-8")
    norm = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    m = FM_RE.match(norm)
    if not m:
        return None, norm
    try:
        data = yaml.safe_load(m.group(1))
    except yaml.YAMLError:
        return None, norm[m.end():]
    return (data if isinstance(data, dict) else None), norm[m.end():]


def _git_show(path: Path) -> str | None:
    """HEAD 版的檔案內容（未追蹤或不存在 → None）。"""
    rel = path.relative_to(ROOT).as_posix()
    r = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=ROOT,
                       capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


class NameAlignmentTest(unittest.TestCase):
    """全庫掃描：name 不一致為 0、目錄數不變。"""

    @classmethod
    def setUpClass(cls):
        cls.skills = sorted(SKILL_ROOT.glob("*/*/SKILL.md"))
        cls.parsed = {p: parse(p) for p in cls.skills}

    def test_skill_dir_count_unchanged(self):
        self.assertEqual(len(self.skills), EXPECTED_DIRS,
                         f"Skill 目錄數必須維持 {EXPECTED_DIRS}")

    def test_no_name_mismatch(self):
        bad = []
        for path, (fm, _body) in self.parsed.items():
            if not isinstance(fm, dict):
                continue  # 無 frontmatter／壞 YAML 屬 SKL-04B 範圍
            name = fm.get("name")
            if name and name != path.parent.name:
                bad.append(f"{path.parent.parent.name}/{path.parent.name}: name={name!r}")
        self.assertEqual(bad, [], "frontmatter name 必須等於目錄 slug")


class LegacyNameTest(unittest.TestCase):
    """28 筆對齊後，原始名稱必須 100% 可從 metadata.legacy_name 找回。"""

    @classmethod
    def setUpClass(cls):
        if not MAP_PATH.is_file():
            raise unittest.SkipTest(f"映射表不存在：{MAP_PATH}")
        data = json.loads(MAP_PATH.read_text(encoding="utf-8"))
        cls.rows = [r for r in data["rows"] if r["status"] == "applied"]
        cls.map_data = data

    def test_map_has_28_applied_rows(self):
        self.assertEqual(len(self.rows), 28, "映射表必須剛好 28 筆 applied")

    def test_every_row_has_before_after_sha(self):
        for r in self.rows:
            self.assertTrue(r.get("sha256_before"), f"{r['slug']} 缺 sha256_before")
            self.assertTrue(r.get("sha256_after"), f"{r['slug']} 缺 sha256_after")
            self.assertNotEqual(r["sha256_before"], r["sha256_after"],
                                f"{r['slug']} 宣告修改但 sha256 未變")

    def test_old_name_preserved_in_metadata(self):
        bad = []
        for r in self.rows:
            path = ROOT / r["file"]
            fm, _ = parse(path)
            self.assertIsInstance(fm, dict, f"{r['slug']} frontmatter 不可解析")
            meta = fm.get("metadata")
            got = meta.get("legacy_name") if isinstance(meta, dict) else None
            if got != r["old_name"]:
                bad.append(f"{r['slug']}: legacy_name={got!r} 期望 {r['old_name']!r}")
        self.assertEqual(bad, [], "原始名稱保留率必須 100%")

    def test_current_sha_matches_map(self):
        """映射表的 sha256_after 必須等於 SKL-04A 當下的檔案內容（歷史快照）。

        注意：映射表記錄的是 SKL-04A 完成時的 sha256。之後 SKL-04C 遷移了其中
        11 筆的頂層欄位至 metadata，因此「現況 sha256」與映射表不同是**預期的**——
        不得以此判定資料損壞。正文與 legacy_name 的完整性由
        test_body_unchanged_vs_head 與 test_old_name_preserved_in_metadata 驗證。
        """
        bad = []
        for r in self.rows:
            path = ROOT / r["file"]
            if not path.is_file():
                bad.append(f"{r['slug']}: 檔案不存在")
                continue
            actual = hashlib.sha256(path.read_bytes()).hexdigest()
            if actual != r["sha256_after"]:
                # 現況與快照不同 → 必須是 SKL-04C 的欄位遷移，且正文未變
                old = subprocess.run(["git", "show", f"{SKL04A_COMMIT}:{r['file']}"],
                                     cwd=ROOT, capture_output=True, text=True).stdout
                if not old:
                    bad.append(f"{r['slug']}: 取不到 SKL-04A（{SKL04A_COMMIT}）版本")
                    continue
                _, old_body = parse_text(old)
                _, new_body = parse(path)
                if old_body != new_body:
                    # SKL-04E 品牌適配後正文可比對：除品牌詞替換外不得有其他差異
                    old_lines = old_body.splitlines()
                    new_lines = new_body.splitlines()
                    if len(old_lines) != len(new_lines) or not all(
                            self._normalize_brand(o) == self._normalize_brand(n)
                            for o, n in zip(old_lines, new_lines)):
                        bad.append(f"{r['slug']}: 正文在 SKL-04A 後被非品牌適配方式更動")
                fm, _ = parse(path)
                meta = fm.get("metadata")
                if not (isinstance(meta, dict) and meta.get("legacy_name") == r["old_name"]):
                    bad.append(f"{r['slug']}: legacy_name 遺失")
        self.assertEqual(bad, [], "SKL-04A 後的變更只能是欄位遷移，不得動正文或遺失 legacy_name")

    # 品牌詞正規化：新（REACH *）與舊（Lib *）品牌詞都折叠成 §，比對其餘文字
    NEW_BRAND_RE = re.compile(
        r"REACH[ ]?(Image|Navo( Pro)?|Nano(2| Pro)?)", re.I)
    OLD_BRAND_RE = re.compile(
        r"lib[\s_-]?(image|navo( pro)?|nano(2| pro)?|tv)|libimage|libnano|libnavo", re.I)

    @classmethod
    def _normalize_brand(cls, s: str) -> str:
        return cls.OLD_BRAND_RE.sub("§", cls.NEW_BRAND_RE.sub("§", s))

    def test_body_unchanged_vs_head(self):
        """fm 閉欄之後的正文自 SKL-04E 基準（08bdb6f）後不得改動——除品牌適配。

        SKL-04E（品牌適配）改動正文屬預期：僅限 Lib→REACH 品牌詞替換。
        除品牌詞外有任何其他差異則失敗。
        """
        bad = []
        for r in self.rows:
            path = ROOT / r["file"]
            old = _git_show(path)
            if old is None:
                continue
            _, old_body = parse_text(old)
            _, new_body = parse(path)
            if old_body != new_body:
                old_lines = old_body.splitlines()
                new_lines = new_body.splitlines()
                if len(old_lines) != len(new_lines):
                    bad.append(r["slug"])
                    continue
                diff_ok = all(
                    self._normalize_brand(o) == self._normalize_brand(n)
                    for o, n in zip(old_lines, new_lines))
                if not diff_ok:
                    bad.append(r["slug"])
        self.assertEqual(bad, [], "SKILL.md 正文除 SKL-04E 品牌適配外必須保持不變")


def parse_text(text: str):
    norm = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    m = FM_RE.match(norm)
    if not m:
        return None, norm
    try:
        data = yaml.safe_load(m.group(1))
    except yaml.YAMLError:
        return None, norm[m.end():]
    return (data if isinstance(data, dict) else None), norm[m.end():]


class MetaJsonUntouchedTest(unittest.TestCase):
    """本輪不得修改任何既有 meta.json。"""

    def test_no_meta_json_in_diff(self):
        r = subprocess.run(["git", "diff", "--name-only", "HEAD"], cwd=ROOT,
                           capture_output=True, text=True)
        changed = [f for f in r.stdout.split() if f.endswith("meta.json")]
        self.assertEqual(changed, [], "既有 meta.json 不得變更")


if __name__ == "__main__":
    unittest.main()
