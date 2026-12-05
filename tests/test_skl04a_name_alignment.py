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
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise AssertionError(f"git show {ref}:{rel} 失敗：{r.stderr.strip()[:200]}")
    return r.stdout


# SKL-04E r3：全文 Regex 守衛已由 Approved Patch Manifest 的 span 重放取代
# （GUARD-02-01 裁決）。本檔保留 SKL-04A 名稱對齊測試；正文守衛見
# tests/test_skl04e_patch_guard.py（verify_bytes 以 byte span 精確比對）。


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
            raise AssertionError(f"必要 artifact 缺失（不得 skip，GUARD-02-02）：{MAP_PATH}")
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
                                     cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
                if not old:
                    bad.append(f"{r['slug']}: 取不到 SKL-04A（{SKL04A_COMMIT}）版本")
                    continue
                _, old_body = parse_text(old)
                _, new_body = parse(path)
                if old_body != new_body:
                    # SKL-04E 品牌適配後：以批准 span 重放比對（同 test_body_unchanged_vs_base）
                    from tests.skl04e_guard_lib import apply_spans, load_patch_manifest
                    patch = load_patch_manifest()
                    span_by_path = {f["path"]: f["spans"] for f in patch["files"]}
                    base_full = old.encode("utf-8")
                    expected_full = apply_spans(base_full, span_by_path.get(r["file"], []))
                    expected_norm = expected_full.decode("utf-8").lstrip("\ufeff").replace(
                        "\r\n", "\n").replace("\r", "\n")
                    _, expected_body = parse_text(expected_norm)
                    if expected_body != new_body:
                        bad.append(f"{r['slug']}: 正文在 SKL-04A 後被非品牌適配方式更動")
                fm, _ = parse(path)
                meta = fm.get("metadata")
                if not (isinstance(meta, dict) and meta.get("legacy_name") == r["old_name"]):
                    bad.append(f"{r['slug']}: legacy_name 遺失")
        self.assertEqual(bad, [], "SKL-04A 後的變更只能是欄位遷移，不得動正文或遺失 legacy_name")

    def test_body_unchanged_vs_base(self):
        """fm 閉欄之後的正文 = SKL-04E 基準（08bdb6f）經批准 span 重放後的結果。

        GUARD-02-01/02（r3）：守衛機制改為 Approved Patch Manifest 的
        byte-span 重放（tests/skl04e_guard_lib.py），不再使用全文 Regex。
        - 覆蓋全庫 297 個 SKILL.md。
        - git 讀取失敗 → 測試失敗（_git_show 抛 AssertionError）。
        """
        from tests.skl04e_guard_lib import load_patch_manifest
        patch = load_patch_manifest()
        span_by_path = {f["path"]: f["spans"] for f in patch["files"]}
        bad = []
        for path in sorted(SKILL_ROOT.glob("*/*/SKILL.md")):
            rel = path.relative_to(ROOT).as_posix()
            base_raw = _git_show(path)
            base_norm = base_raw.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
            m = FM_RE.match(base_norm)
            base_body = base_norm[m.end():] if m else base_norm
            _, new_body = parse(path)
            spans = span_by_path.get(rel, [])
            # 全文座標 → 正文座標：base_body 從全文 offset（fm 長度）開始。
            # span 的 byte_offset 是全文座標；改以全文 bytes 重放後再取正文，
            # 避免座標換算錯誤。
            base_full = _git_show(path).encode("utf-8")
            from tests.skl04e_guard_lib import apply_spans
            expected_full = apply_spans(base_full, spans)
            expected_norm = expected_full.decode("utf-8").lstrip("\ufeff").replace(
                "\r\n", "\n").replace("\r", "\n")
            em = FM_RE.match(expected_norm)
            expected_body = expected_norm[em.end():] if em else expected_norm
            if expected_body != new_body:
                exp_lines = expected_body.splitlines()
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


class MetaJsonUntouchedTest(unittest.TestCase):
    """本輪不得修改任何既有 meta.json。"""

    def test_no_meta_json_in_diff(self):
        r = subprocess.run(["git", "diff", "--name-only", "HEAD"], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        changed = [f for f in r.stdout.split() if f.endswith("meta.json")]
        self.assertEqual(changed, [], "既有 meta.json 不得變更")


if __name__ == "__main__":
    unittest.main()
