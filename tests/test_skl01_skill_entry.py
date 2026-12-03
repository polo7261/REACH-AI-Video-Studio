"""SKL-01：chaoge-storyboard 納入 Skill 庫驗收（讀真實 repo 檔）。

- skill/短劇漫劇/chaoge-storyboard/ 可被 _skill_dirs() 掃到
- meta.json 欄位齊（cn_tc/version/author 來源標註）；SKILL.md frontmatter 僅 name+description
- 三語：SKILL.md（繁中）＋ SKILL.zh-Hans.md（簡中原文）；references 三支頂層 md（tc＋sc）
- 繁中化抽查：鏡頭/資訊/影片/預設/拍攝 等台灣用語存在、且主檔無殘留簡體「镜头」
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "skill" / "短劇漫劇" / "chaoge-storyboard"

TC_ONLY_TOKENS = ("鏡頭", "資產", "場景", "預設", "拍攝")
SC_TOKENS = ("镜头", "资产", "场景")


class SkillEntryTest(unittest.TestCase):
    def test_scanned_by_skill_dirs(self):
        from app import _skill_dirs
        info = _skill_dirs().get("chaoge-storyboard")
        self.assertIsNotNone(info, "chaoge-storyboard 未被 _skill_dirs() 掃到")
        self.assertEqual(info["category"], "短劇漫劇")

    def test_meta_json_fields(self):
        m = json.loads((SKILL_DIR / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(m["cn_tc"], "超哥分鏡劇本")
        self.assertEqual(m["cn_sc"], "chaoge 分镜剧本")
        self.assertEqual(m["version"], "1.1.0")
        self.assertEqual(m["author"], "超级AI客")
        for key in ("desc_tc", "desc_sc", "desc_en"):
            self.assertTrue(m.get(key), f"meta.json 缺 {key}")

    def test_skill_md_frontmatter_minimal(self):
        text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        m = re.match(r"^---\n(.*?)\n---\n\n", text, re.S)
        self.assertIsNotNone(m, "SKILL.md 缺 frontmatter")
        fm = m.group(1)
        self.assertIn("name: chaoge-storyboard", fm)
        self.assertIn("description:", fm)

    def test_traditional_conversion_tokens(self):
        text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        for t in TC_ONLY_TOKENS:
            self.assertIn(t, text)
        self.assertNotIn("镜头", text)
        self.assertNotIn("信息", text)

    def test_simplified_variant_kept(self):
        text = (SKILL_DIR / "SKILL.zh-Hans.md").read_text(encoding="utf-8")
        for t in SC_TOKENS:
            self.assertIn(t, text)

    def test_reference_files_present(self):
        for name in ("workflow.md", "storyboard-schema.md", "quality-control.md"):
            self.assertTrue((SKILL_DIR / name).is_file(), f"缺 {name}")
            self.assertTrue((SKILL_DIR / (name.replace(".md", ".zh-Hans.md"))).is_file(),
                            f"缺 {name} 簡中版")

    def test_extras_listed_by_api_shape(self):
        import app as appmod
        info = appmod._skill_dirs()["chaoge-storyboard"]
        extras = sorted(p.name for p in info["dir"].glob("*.md")
                        if p.name != "SKILL.md"
                        and not re.search(r"\.(zh-Hans|en)\.md$", p.name))
        self.assertEqual(extras, ["quality-control.md", "storyboard-schema.md", "workflow.md"])


if __name__ == "__main__":
    unittest.main()
