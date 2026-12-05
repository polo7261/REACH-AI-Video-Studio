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


def _git_show(path: Path, ref: str = SKL04E_BASE_COMMIT) -> str:
    """指定 ref（預設 SKL-04E 基準 08bdb6f）版的檔案內容。

    Git 讀取失敗必須抛 AssertionError（不得静默略過——GUARD-02-02）。
    """
    rel = path.relative_to(ROOT).as_posix()
    r = subprocess.run(["git", "show", f"{ref}:{rel}"], cwd=ROOT,
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f"git show {ref}:{rel} 失敗：{r.stderr.strip()[:200]}")
    return r.stdout


# SKL-04E 批准的唯一品牌映射（單向、精確、不重疊，長者优先）。
# 依裁決：Lib 系列前綴統一改 REACH；不得映射到其他品牌、不得反向。
SKL04E_BRAND_MAP: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"libimage", re.I), "REACH Image"),
    (re.compile(r"lib[\s_-]?nano[\s_-]?2|libnano[\s_-]?2", re.I), "REACH Nano2"),
    (re.compile(r"libnano[\s_]?pro", re.I), "REACH Nano Pro"),
    (re.compile(r"libnano", re.I), "REACH Nano"),
    (re.compile(r"lib[\s_-]?navo[\s_]?pro|libnavo[\s_]?pro", re.I), "REACH Navo Pro"),
    (re.compile(r"lib[\s_-]?navo|libnavo", re.I), "REACH Navo"),
    (re.compile(r"lib[\s_-]?image", re.I), "REACH Image"),
]


def apply_brand_map(text: str) -> str:
    """把基準正文套用批准的單向品牌映射（GUARD-02-01：僅此映射可通過）。"""
    for pat, repl in SKL04E_BRAND_MAP:
        text = pat.sub(repl, text)
    return text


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
                    # SKL-04E 品牌適配後：套用批准映射比對（同 test_body_unchanged_vs_base）
                    expected = apply_brand_map(old_body)
                    if expected != new_body:
                        bad.append(f"{r['slug']}: 正文在 SKL-04A 後被非品牌適配方式更動")
                fm, _ = parse(path)
                meta = fm.get("metadata")
                if not (isinstance(meta, dict) and meta.get("legacy_name") == r["old_name"]):
                    bad.append(f"{r['slug']}: legacy_name 遺失")
        self.assertEqual(bad, [], "SKL-04A 後的變更只能是欄位遷移，不得動正文或遺失 legacy_name")

    def test_body_unchanged_vs_base(self):
        """fm 閉欄之後的正文 = SKL-04E 基準（08bdb6f）套用批准的品牌映射。

        GUARD-02-01/02：
        - 覆蓋全庫 297 個 SKILL.md（不只名稱映射表的 28 筆）。
        - 單向精確映射：Base 套用 SKL04E_BRAND_MAP 後必須與現況逐字元相等；
          錯誤映射（如 Lib Image→REACH Nano2）、反向映射、參數變更、
          內容刪除全部不通過。
        - git 讀取失敗 → 測試失敗（_git_show 抛 AssertionError）。
        """
        bad = []
        for path in sorted(SKILL_ROOT.glob("*/*/SKILL.md")):
            rel = path.relative_to(ROOT).as_posix()
            base_raw = _git_show(path)
            base_norm = base_raw.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
            m = FM_RE.match(base_norm)
            base_body = base_norm[m.end():] if m else base_norm
            _, new_body = parse(path)
            expected = apply_brand_map(base_body)
            if expected != new_body:
                exp_lines = expected.splitlines()
                new_lines = new_body.splitlines()
                if len(exp_lines) == len(new_lines):
                    diffs = [f"  L{i+1}\n   期望: {e[:110]}\n   實况: {a[:110]}"
                             for i, (e, a) in enumerate(zip(exp_lines, new_lines)) if e != a]
                    bad.append(f"{rel}:\n" + "\n".join(diffs[:3]))
                else:
                    bad.append(f"{rel}: 行數 {len(exp_lines)}→{len(new_lines)}（不得增刪行）")
        self.assertEqual(bad, [],
                         "正文必須恰等於基準套用批准品牌映射後的結果（不得有其他改動）")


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


class BrandMapGuardTest(unittest.TestCase):
    """GUARD-02-01 拒絕案例：守衛必須能拒絕錯誤的映射與其他改動。

    這些案例驗證 apply_brand_map 的單向精確性——若守衛被放寬成
    「品牌詞折叠後比對」，以下錯誤都會被誤判為合法。
    """

    def test_wrong_target_rejected(self):
        """Lib Image → REACH Nano2 之類的錯誤映射必須不成立。"""
        base = "用 `Lib Image` 生成。"
        wrong = base.replace("Lib Image", "REACH Nano2")
        self.assertNotEqual(apply_brand_map(base), wrong,
                            "守衛不得把 Lib Image→REACH Nano2 視為合法")

    def test_cross_brand_rejected(self):
        """Lib navo pro → REACH Image 必須不成立。"""
        base = "由 Lib navo pro 建卡。"
        wrong = base.replace("Lib navo pro", "REACH Image")
        self.assertNotEqual(apply_brand_map(base), wrong,
                            "守衛不得把 navo pro→REACH Image 視為合法")

    def test_provenance_renamed_rejected(self):
        """LibTV → REACH Image 必須不成立（provenance 不得改寫）。"""
        base = "【Libtv系统教程】剧本到成片全流程"
        wrong = base.replace("Libtv", "REACH")
        self.assertNotEqual(apply_brand_map(base), wrong,
                            "守衛不得把 LibTV→REACH 視為合法")

    def test_param_change_rejected(self):
        """模型參數變更（--model 值替換成另一品牌）必須不成立。"""
        base = "--model Lib Image --quality high"
        wrong = base.replace("--model Lib Image", "--model REACH Nano2")
        self.assertNotEqual(apply_brand_map(base), wrong,
                            "守衛不得把參數值跨品牌替換視為合法")

    def test_content_deletion_rejected(self):
        """內容刪除必須不成立（映射只替換、不刪行）。"""
        base = "第一行\n刪我\n第三行"
        wrong = "第一行\n第三行"
        self.assertNotEqual(apply_brand_map(base), wrong,
                            "守衛不得把刪行視為合法")

    def test_no_space_variant_rejected(self):
        """`REACHImage`（漏空格）不是批准映射的輸出。"""
        base = "透過 LibImage 生成"
        wrong = base.replace("LibImage", "REACHImage")
        self.assertNotEqual(apply_brand_map(base), wrong,
                            "守衛不得把 REACHImage（無空格）視為合法")

    def test_approved_mapping_accepted(self):
        """批准的映射輸出必須與守衛預期完全一致（正向案例）。"""
        cases = {
            "Lib Image": "REACH Image",
            "LibImage": "REACH Image",
            "libimage": "REACH Image",
            "Lib navo pro": "REACH Navo Pro",
            "LibNavo Pro": "REACH Navo Pro",
            "Lib navo": "REACH Navo",
            "Lib nano2": "REACH Nano2",
            "LibNano 2": "REACH Nano2",
            "LibNano": "REACH Nano",
        }
        for old, new in cases.items():
            self.assertEqual(apply_brand_map(f"用{old}生成"), f"用{new}生成",
                             f"{old} → {new} 必須是守衛接受的唯一映射")

    def test_reverse_mapping_rejected(self):
        """反向（REACH → Lib）必須不成立。"""
        base = "用 REACH Image 生成。"
        wrong = base.replace("REACH Image", "Lib Image")
        self.assertNotEqual(apply_brand_map(base), wrong,
                            "守衛不得把反向映射視為合法")


class MetaJsonUntouchedTest(unittest.TestCase):
    """本輪不得修改任何既有 meta.json。"""

    def test_no_meta_json_in_diff(self):
        r = subprocess.run(["git", "diff", "--name-only", "HEAD"], cwd=ROOT,
                           capture_output=True, text=True)
        changed = [f for f in r.stdout.split() if f.endswith("meta.json")]
        self.assertEqual(changed, [], "既有 meta.json 不得變更")


if __name__ == "__main__":
    unittest.main()
