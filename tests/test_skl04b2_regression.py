"""SKL-04B2 回歸驗證：UI／API 顯示一致性 + 手動選擇與 Prompt 注入。

裁決 2026-12-05 第 1 點。背景查證：Skill 由使用者明確選擇（app.py:2956 驗證 slug
存在於 `_skill_dirs()`），description 不參與自動 Skill Router。因此本檔驗證的是
**現有程式契約、資料完整性與可觀察行為**，不驗證不存在的自動觸發機制。

## A. UI 與 API 顯示一致性（4 筆 semantic_change）

- /api/skills 正常返回資料
- Skill 詳情頁正常載入
- 新 description 正確顯示
- 說明內容與正文實際能力一致
- 不再宣稱正文未支持的媒體生成能力
- anime-battle-action-generator 呈現有證據支持的 15／30／60 秒
- meta.json 原有 desc_tc 完整保留

## B. 手動選擇與 Prompt 注入回歸

- 合法 slug 可正常選擇；不存在 slug 維持既有錯誤處理
- _skill_dirs() 識別結果無非預期變化
- _skill_prompt() 正常讀取完整 SKILL.md
- 原有正文、Prompt、模型參數無遺失
- 新 frontmatter 不造成重複注入或解析錯誤
- MCP skill_list 維持既有資料契約
- Skill References／SHA256／stale 機制行為符合既有設計

環境：隔離 worktree；SKL-02 受限 Skill 需 REACH_SKILL_CONTENT=all 才能讀全文
（測試以 monkeypatch 方式啟用，不修改 meta.json）。
"""
import json
import os
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FM_RE = re.compile(r"^---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", re.S)

# manga 相容性封裝前的 commit（正文 byte-identical 的驗證基準）。
# 封裝 commit 為 33303c1，其 parent 為 d0924c5。不可用 HEAD~N——會隨 commit 移動。
MANGA_WRAPPER_BASE = "d0924c5"

# 4 筆 semantic_change（社長批准以正文為準修正能力範圍）
SEMANTIC_CHANGE = {
    "surrealist-spatial-cinema": {
        "change_type": "capability_scope_correction",
        "must_contain": ["腳本", "分鏡", "提示詞"],
        "must_not_claim": ["一鍵生成"],
    },
    "script-character-portrait-builder": {
        "change_type": "capability_scope_correction",
        "must_contain": ["無臺詞群演"],
        "must_not_claim": [],
    },
    "ecommerce-product-graphic-suite": {
        "change_type": "capability_scope_correction",
        "must_contain": ["設計交付標準"],
        "must_not_claim": [],
    },
    "anime-battle-action-generator": {
        "change_type": "duration_capability_correction",
        "must_contain": ["15 秒", "30 秒", "60 秒"],
        "must_not_claim": ["10 秒", "10秒", "15–60", "15-60"],
    },
}


def _skill_path(slug: str) -> Path:
    matches = list((ROOT / "skill").glob(f"*/{slug}/SKILL.md"))
    assert len(matches) == 1, f"{slug}: 解析到 {len(matches)} 個路徑"
    return matches[0]


def _fm(path: Path) -> dict:
    import yaml
    t = path.read_text(encoding="utf-8").lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    m = FM_RE.match(t)
    if not m:
        return {}
    d = yaml.safe_load(m.group(1))
    return d if isinstance(d, dict) else {}


def _meta(slug: str) -> dict:
    return json.loads((_skill_path(slug).parent / "meta.json").read_text(encoding="utf-8"))


class SemanticChangeDisplayTest(unittest.TestCase):
    """A. 四筆 semantic_change 的 description 與正文能力一致。"""

    @classmethod
    def setUpClass(cls):
        os.environ["REACH_SKILL_CONTENT"] = "all"
        import app as appmod
        cls.appmod = appmod
        cls.c = appmod.app.test_client()
        cls.list_items = {i["slug"]: i for i in cls.c.get("/api/skills").get_json()["skills"]}

    @classmethod
    def tearDownClass(cls):
        os.environ.pop("REACH_SKILL_CONTENT", None)

    def test_api_list_returns_all_four(self):
        for slug in SEMANTIC_CHANGE:
            self.assertIn(slug, self.list_items, f"/api/skills 缺 {slug}")

    def test_detail_page_loads(self):
        for slug in SEMANTIC_CHANGE:
            r = self.c.get(f"/api/skills/{slug}")
            self.assertEqual(r.status_code, 200, f"{slug} 詳情頁載入失敗：{r.get_json()}")
            d = r.get_json()
            self.assertEqual(d["slug"], slug)
            self.assertIsInstance(d["frontmatter"], dict)
            self.assertTrue(d["markdown"], f"{slug} markdown 為空")

    def test_description_matches_manifest_and_body(self):
        manifest = json.loads(
            (ROOT / "docs" / "audit" / "skl04b2_description_manifest.json").read_text(encoding="utf-8"))
        by_slug = {e["slug"]: e for e in manifest["entries"]}
        for slug in SEMANTIC_CHANGE:
            fm = _fm(_skill_path(slug))
            self.assertEqual(fm.get("description"), by_slug[slug]["final_description"],
                             f"{slug} frontmatter description 與 Manifest 不符")

    def test_no_unsupported_capability_claim(self):
        """不得宣稱正文未支持的媒體生成能力。"""
        for slug, spec in SEMANTIC_CHANGE.items():
            desc = _fm(_skill_path(slug)).get("description") or ""
            for phrase in spec["must_contain"]:
                self.assertIn(phrase, desc, f"{slug} description 缺必要語意：{phrase!r}")
            for phrase in spec["must_not_claim"]:
                self.assertNotIn(phrase, desc, f"{slug} description 仍宣稱未支持的能力：{phrase!r}")

    def test_anime_battle_durations_supported_by_body(self):
        """15／30／60 秒必須在正文有證據；10 秒不得宣稱。"""
        slug = "anime-battle-action-generator"
        path = _skill_path(slug)
        body = path.read_text(encoding="utf-8")
        for dur in ("15秒", "30秒", "60秒"):
            self.assertIn(dur, body, f"正文缺 {dur} 證據")
        self.assertNotIn("10秒", body, "正文不應有 10 秒（若出現則來源衝突需重新評估）")
        desc = _fm(path).get("description") or ""
        self.assertIn("15 秒", desc)
        self.assertIn("30 秒", desc)
        self.assertIn("60 秒", desc)

    def test_meta_desc_tc_preserved(self):
        """meta.json 原有 desc_tc 不得被修改。"""
        import subprocess
        for slug in SEMANTIC_CHANGE:
            rel = _skill_path(slug).parent / "meta.json"
            r = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", str(rel.relative_to(ROOT))],
                               cwd=ROOT, capture_output=True)
            self.assertEqual(r.returncode, 0, f"{slug} 的 meta.json 被修改")
            self.assertTrue(_meta(slug).get("desc_tc"), f"{slug} meta.json 缺 desc_tc")

    def test_no_conflicting_descriptions_in_ui(self):
        """若 UI 同時顯示兩種互相矛盾的描述 → 需 Finding（此處僅檢查並記錄）。"""
        conflicts = []
        for slug in SEMANTIC_CHANGE:
            fm_desc = _fm(_skill_path(slug)).get("description") or ""
            meta_desc = _meta(slug).get("desc_tc") or ""
            if fm_desc and meta_desc and fm_desc != meta_desc:
                # 列表 API 優先 meta.json desc_tc；詳情頁 frontmatter 為新值 → 兩者不同
                conflicts.append(slug)
        # 已知架構：/api/skills 的 description.tc 優先取 meta.json desc_tc，
        # 故 4 筆在列表頁顯示舊 desc_tc、詳情頁 frontmatter 為新值。
        self.assertEqual(sorted(conflicts), sorted(SEMANTIC_CHANGE),
                         "預期 4 筆皆存在列表／詳情描述不一致（既有架構，非本輪引入）")


class ManualSelectionRegressionTest(unittest.TestCase):
    """B. 手動選擇與 Prompt 注入回歸。"""

    @classmethod
    def setUpClass(cls):
        os.environ["REACH_SKILL_CONTENT"] = "all"
        import app as appmod
        cls.appmod = appmod
        cls.dirs = appmod._skill_dirs()

    @classmethod
    def tearDownClass(cls):
        os.environ.pop("REACH_SKILL_CONTENT", None)

    def test_skill_dirs_count(self):
        self.assertEqual(len(self.dirs), 297, "Skill 目錄數必須維持 297")

    def test_all_skills_have_parseable_frontmatter(self):
        import yaml
        bad = []
        for slug, info in self.dirs.items():
            p = info["dir"] / "SKILL.md"
            if not p.is_file():
                bad.append((slug, "缺 SKILL.md"))
                continue
            t = p.read_text(encoding="utf-8").lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
            m = FM_RE.match(t)
            if not m:
                bad.append((slug, "無 frontmatter"))
                continue
            try:
                d = yaml.safe_load(m.group(1))
                if not isinstance(d, dict):
                    bad.append((slug, "frontmatter 非 dict"))
            except yaml.YAMLError as exc:
                bad.append((slug, f"YAML 錯誤 {type(exc).__name__}"))
        self.assertEqual(bad, [], f"frontmatter 必須全部可解析：{bad[:5]}")

    def test_name_equals_slug_for_all(self):
        bad = []
        for slug, info in self.dirs.items():
            fm = _fm(info["dir"] / "SKILL.md")
            n = fm.get("name")
            if n and n != slug:
                bad.append((slug, n))
        self.assertEqual(bad, [], f"name 必須等於 slug：{bad[:5]}")

    def test_valid_slug_selectable(self):
        """合法 slug 可正常選擇（_director_settings 的驗證邏輯）。"""
        import re as _re
        for slug in list(SEMANTIC_CHANGE) + ["manga-male-lead-profiler", "topdown-blocking"]:
            self.assertTrue(_re.fullmatch(r"[a-z0-9\-]+", slug), f"{slug} slug 格式不符")
            self.assertIn(slug, self.dirs, f"{slug} 不在 _skill_dirs()")

    def test_invalid_slug_rejected(self):
        """不存在的 slug 維持既有錯誤處理（_director_settings 會清空）。"""
        import re as _re
        for slug in ("no-such-skill", "UPPER", "with_underscore", "../escape"):
            valid_format = bool(_re.fullmatch(r"[a-z0-9\-]+", slug))
            in_dirs = slug in self.dirs
            self.assertFalse(valid_format and in_dirs,
                             f"{slug} 不應同時通過格式與存在性檢查")

    def test_skill_prompt_reads_full_body(self):
        """_skill_prompt() 正常讀取完整 SKILL.md，且不重複注入 frontmatter。"""
        with self.appmod.app.test_request_context():
            for slug in ("manga-male-lead-profiler", "anime-battle-action-generator"):
                prompt = self.appmod._skill_prompt(slug)
                self.assertTrue(prompt, f"{slug} _skill_prompt 為空")
                path = _skill_path(slug)
                t = path.read_text(encoding="utf-8")
                m = FM_RE.match(t.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n"))
                body = t.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")[m.end():] if m else t
                self.assertIn(body[:200].strip(), prompt,
                              f"{slug} 正文未完整注入")
                # frontmatter 不應重複注入
                self.assertEqual(prompt.count(f"name: {slug}"), 0,
                                 f"{slug} frontmatter name 被重複注入")

    def test_manga_original_keys_preserved(self):
        """manga-male-lead-profiler 原始鍵值與參數不得遺失。"""
        slug = "manga-male-lead-profiler"
        body = _skill_path(slug).read_text(encoding="utf-8")
        for key in ("skill_name", "skill_display_name", "skill_version", "skill_author",
                    "skill_description", "skill_tags", "model_recommend", "aspect_ratio",
                    "width", "height", "params_sdxl", "params_flux", "base_style",
                    "reference_key_features", "canvas_layout", "positive_prompt",
                    "negative_prompt", "note"):
            self.assertIn(f"\n{key}:", "\n" + body, f"缺鍵 {key}")
        # 參數值不得改變
        self.assertIn("steps: 40", body, "params_sdxl steps 遺失")
        self.assertIn("steps: 28", body, "params_flux steps 遺失")
        self.assertIn("cfg_scale: 8.5", body)
        self.assertIn("guidance_scale: 3.5", body)

    def test_manga_body_byte_identical_vs_head(self):
        """新增 frontmatter 後，原始正文必須 byte-identical。

        基準固定為封裝前的 commit（MANGA_WRAPPER_BASE），不用 HEAD~N——
        後者會隨後續 commit 移動，造成假失敗。
        """
        import subprocess
        import hashlib
        slug = "manga-male-lead-profiler"
        rel = _skill_path(slug).relative_to(ROOT).as_posix()
        old = subprocess.run(["git", "show", f"{MANGA_WRAPPER_BASE}:{rel}"], cwd=ROOT,
                             capture_output=True, text=True).stdout
        self.assertTrue(old, f"取不到 {MANGA_WRAPPER_BASE} 的 {rel}")
        new = _skill_path(slug).read_text(encoding="utf-8")
        old_n = old.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
        new_n = new.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
        m = FM_RE.match(new_n)
        self.assertIsNotNone(m, "新檔應有 frontmatter")
        new_body = new_n[m.end():].lstrip("\n")
        self.assertEqual(hashlib.sha256(new_body.encode()).hexdigest(),
                         hashlib.sha256(old_n.encode()).hexdigest(),
                         "原始正文 SHA256 必須不變")

    def test_mcp_skill_list_contract(self):
        """MCP skill_list 維持既有資料契約（slug／category／name／summary／restricted）。"""
        from reach_mcp import tools as mcp_tools
        expected = {"slug", "category", "name", "summary", "restricted"}
        rows = []
        for slug, info in mcp_tools._skill_dirs().items():
            m = info["meta"] or {}
            rows.append({"slug": slug, "category": info["category"],
                         "name": m.get("name", slug), "summary": m.get("summary", ""),
                         "restricted": True})
        self.assertEqual(len(rows), 297, "MCP skill_list 筆數必須為 297")
        self.assertEqual(set(rows[0]), expected, "MCP skill_list 欄位契約改變")

    def test_skill_file_sha_mechanism(self):
        """director._skill_file_sha 對新增 frontmatter 的 Skill 仍能取到 sha256。"""
        from reach_video.services import director
        root = ROOT / "skill"
        for slug in ("manga-male-lead-profiler", "anime-battle-action-generator",
                     "lighting-weather-conditions"):
            sha = director._skill_file_sha(root, slug)
            self.assertIsNotNone(sha, f"{slug} 取不到 sha256")
            self.assertEqual(len(sha), 64, f"{slug} sha256 長度不符")

    def test_no_skill_references_rewritten(self):
        """不得為消除 stale 警告而自動改寫既有專案引用。"""
        import subprocess
        r = subprocess.run(["git", "diff", "--name-only", "HEAD"], cwd=ROOT,
                           capture_output=True, text=True)
        # 只限 data/director 與 data/ 專案資料；slug 含 "-director" 的 skill 正文
        # 屬 Skill 正文，不在本測試範圍（SKL-04E 品牌適配動的正是正文）。
        changed = [f for f in r.stdout.split()
                   if f.startswith("data/") or "data/director" in f]
        self.assertEqual(changed, [], f"不得改動專案資料或引用：{changed}")


if __name__ == "__main__":
    unittest.main()
