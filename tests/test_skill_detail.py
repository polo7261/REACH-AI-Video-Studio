"""SKL-01 追加：Skill 詳情頁 frontmatter 修正（紅燈先行）。

- BUG-1：frontmatter 以 YAML 解析（LF／CRLF／BOM），詳情頁回鍵值 dict，不再是原始字串
  （行尾反斜線、「---」被印出的根因）；含中文長 description 須完整解析。
- BUG-2：單一事實來源——frontmatter `name` 為顯示名；dir slug 不一致時以 `name_mismatch` 警告。
- 類別：frontmatter `metadata.category` 作為類別來源（優先於目錄名）。

環境：temp skill 樹（mock.patch appmod.SKILLS）；/api/skills/* 屬 PUBLIC_PREFIXES（免登入）。
"""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock


class SkillDetailFrontmatterTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="skill-detail-")
        root = Path(self._tmp.name)
        self.cat = root / "測試分類"
        self.cat.mkdir()
        import app as appmod
        self.appmod = appmod
        self._patch_skills = mock.patch.object(appmod, "SKILLS", root)
        self._patch_skills.start()
        self.c = appmod.app.test_client()

    def tearDown(self):
        self._patch_skills.stop()
        self._tmp.cleanup()

    def _mk(self, slug, fm=None, *, newline="\n", bom=False, raw=None):
        d = self.cat / slug
        d.mkdir(parents=True, exist_ok=True)
        (d / "meta.json").write_text(
            json.dumps({"cn_tc": slug, "version": "1", "content_access": "all"}, ensure_ascii=False), encoding="utf-8")
        if raw is None:
            lines = []
            for k, v in (fm or {}).items():
                if isinstance(v, dict):
                    lines.append(f"{k}:")
                    lines += [f"  {k2}: \"{v2}\"" for k2, v2 in v.items()]
                else:
                    lines.append(f"{k}: \"{v}\"")
            raw = "---\n" + "\n".join(lines) + "\n---\n\n# 內文\n\n段落一。\n"
        text = ("\ufeff" if bom else "") + raw
        (d / "SKILL.md").write_bytes(text.replace("\n", newline).encode("utf-8"))
        return d

    def _detail(self, slug):
        r = self.c.get(f"/api/skills/{slug}")
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()

    def _list_by_slug(self):
        return {i["slug"]: i for i in self.c.get("/api/skills").get_json()["skills"]}

    # --- BUG-1：YAML 解析 ---
    def test_lf_long_chinese_description_parsed(self):
        self._mk("sample-skill", {
            "name": "sample-skill",
            "title": "範例 Skill",
            "description": "很長的中文描述：含冒號；分號、逗號，與「引號」及 (括號)，"
                           "敘述跨多種標點——驗證雙引號字串完整解析不斷行、行尾無反斜線。",
            "version": "1.2.0",
            "metadata": {"author": "REACH AI Video Studio", "category": "測試分類"},
        })
        d = self._detail("sample-skill")
        fm = d["frontmatter"]
        self.assertIsInstance(fm, dict, "frontmatter 必須是鍵值 dict（不是原始字串）")
        self.assertEqual(fm["name"], "sample-skill")
        self.assertEqual(fm["title"], "範例 Skill")
        self.assertTrue(fm["description"].endswith("行尾無反斜線。"),
                        f"長描述被截斷或夾帶轉義：{fm['description'][-30:]}")
        self.assertEqual(fm["metadata"]["category"], "測試分類")
        self.assertNotIn("\\", json.dumps(fm, ensure_ascii=False), "鍵值不得含反斜線")
        self.assertNotIn("---", d["markdown"][:4], "內文不得以 --- 開頭")
        self.assertTrue(d["markdown"].startswith("# 內文"))

    def test_crlf_parsed(self):
        self._mk("crlf-skill", {"name": "crlf-skill", "description": "CRLF 描述：可行尾。"},
                 newline="\r\n")
        d = self._detail("crlf-skill")
        self.assertEqual(d["frontmatter"]["name"], "crlf-skill")
        self.assertEqual(d["frontmatter"]["description"], "CRLF 描述：可行尾。")
        self.assertTrue(d["markdown"].startswith("# 內文"))

    def test_bom_parsed(self):
        self._mk("bom-skill", {"name": "bom-skill", "description": "BOM 描述：可解析。"},
                 bom=True)
        d = self._detail("bom-skill")
        self.assertEqual(d["frontmatter"]["name"], "bom-skill")
        self.assertEqual(d["frontmatter"]["description"], "BOM 描述：可解析。")

    def test_no_frontmatter_returns_empty_dict(self):
        self._mk("plain-skill", raw="# 純內文\n\n無 frontmatter。\n")
        d = self._detail("plain-skill")
        self.assertEqual(d["frontmatter"], {})
        self.assertIn("純內文", d["markdown"])

    # --- 類別來源 ---
    def test_category_from_frontmatter_metadata(self):
        # frontmatter metadata.category 覆蓋目錄名（dir＝測試分類、frontmatter＝分鏡前期）
        self._mk("cat-skill", {"name": "cat-skill", "description": "類別來源。",
                               "metadata": {"category": "分鏡前期"}})
        self.assertEqual(self._list_by_slug()["cat-skill"]["category"], "分鏡前期")

    # --- BUG-2：名稱不一致警告 ---
    def test_name_mismatch_flagged(self):
        self._mk("dir-slug-name", {"name": "frontmatter-name", "description": "不一致。"})
        item = self._list_by_slug()["dir-slug-name"]
        self.assertTrue(item["name_mismatch"], "列表必須標記 name 不一致")
        self.assertEqual(item["name"], "frontmatter-name")
        d = self._detail("dir-slug-name")
        self.assertEqual(d["name"], "frontmatter-name")
        self.assertTrue(d["name_mismatch"])

    def test_name_consistent_no_mismatch(self):
        self._mk("consistent-skill", {"name": "consistent-skill", "description": "一致。"})
        item = self._list_by_slug()["consistent-skill"]
        self.assertFalse(item["name_mismatch"])
        self.assertEqual(item["name"], "consistent-skill")


# --- r1 P1：yaml.safe_load 取代手寫 parser ---
class SafeLoadFrontmatterTest(unittest.TestCase):
    """直接以函式層驗證 _parse_frontmatter 的 safe_load 行為。"""

    @classmethod
    def setUpClass(cls):
        import app as appmod
        cls.appmod = appmod

    def test_safe_load_called_with_fm_body(self):
        with mock.patch.object(self.appmod.yaml, "safe_load", return_value={"name": "mocked"}) as m:
            fm, body = self.appmod._parse_frontmatter("---\nname: real\n---\n\n# 內文\n")
        m.assert_called_once_with("name: real")
        self.assertEqual(fm, {"name": "mocked"})
        self.assertEqual(body, "# 內文\n")

    def test_python_object_tag_rejected_not_executed(self):
        probe = Path(tempfile.gettempdir()) / "skl01-safe-load-probe-should-not-exist"
        if probe.exists():
            probe.unlink()
        raw = f"---\nname: x\npayload: !!python/object/apply:os.system ['touch {probe}']\n---\n\n# 內文\n"
        fm, body = self.appmod._parse_frontmatter(raw)
        self.assertEqual(fm, {}, "不安全的 YAML 標籤必須被拒絕，回空 dict")
        self.assertIn("!!python/object", body, "原文回傳（不擋瀏覽）")
        self.assertFalse(probe.exists(), "safe_load 不得執行任意 Python 物件")
        if probe.exists():  # 保險清理
            probe.unlink()

    def test_folded_scalar_parsed(self):
        raw = "---\ndescription: >\n  第一行\n  第二行\n---\n\n# 內文\n"
        fm, _ = self.appmod._parse_frontmatter(raw)
        # fm 區塊止於 ---（無尾隨換行）→ clip chomping 不產生末尾 \n
        self.assertEqual(fm["description"], "第一行 第二行")

    def test_literal_block_parsed(self):
        raw = "---\nnotes: |\n  甲\n  乙\n---\n\n# 內文\n"
        fm, _ = self.appmod._parse_frontmatter(raw)
        self.assertEqual(fm["notes"], "甲\n乙")

    def test_quoted_colon_parsed(self):
        raw = '---\ndescription: "鍵: 值"\n---\n\n# 內文\n'
        fm, _ = self.appmod._parse_frontmatter(raw)
        self.assertEqual(fm["description"], "鍵: 值")

    def test_non_dict_and_empty_fm_rejected(self):
        fm, body = self.appmod._parse_frontmatter("---\n純字串\n---\n\n# 內文\n")
        self.assertEqual((fm, body), ({}, "---\n純字串\n---\n\n# 內文\n"))
        # 完全空的 fm（---\n---\n）：無內容行可供 regex 配對 → 視同無 frontmatter（與 r0 手寫版一致）
        fm, body = self.appmod._parse_frontmatter("---\n---\n\n# 內文\n")
        self.assertEqual(fm, {})
        self.assertEqual(body, "---\n---\n\n# 內文\n")


if __name__ == "__main__":
    unittest.main()
