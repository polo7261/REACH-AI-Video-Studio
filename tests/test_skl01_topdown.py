"""SKL-01 追加：topdown-blocking「俯視圖調度導演」上架驗收（讀真實 repo 檔）。

- skill/分鏡前期/topdown-blocking/ 可被 _skill_dirs() 掃到；category=分鏡前期
- 顯示名稱 俯視圖調度導演、slug topdown-blocking、v0.2.2、author REACH AI Video Studio（自有，無授權疑慮）
- cover.png 存在且 /api/skills/topdown-blocking/cover 可載入
- scripts/blocking.py 為本地 CLI：Skill 掃描／列表／詳情不得執行任何腳本
- 附帶測試：skill 目錄內 python -m unittest discover -s tests 全綠（子程序）
- SKILL.md 對頂層 md 的相對連結必須可解析（references/ 已頂層化，不留懸空連結）
"""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "skill" / "分鏡前期" / "topdown-blocking"


class TopdownBlockingTest(unittest.TestCase):
    def test_scanned_with_category(self):
        from app import _skill_dirs
        info = _skill_dirs().get("topdown-blocking")
        self.assertIsNotNone(info, "topdown-blocking 未被 _skill_dirs() 掃到")
        self.assertEqual(info["category"], "分鏡前期")

    def test_meta_json_fields(self):
        m = json.loads((SKILL_DIR / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(m["cn_tc"], "俯視圖調度導演")
        self.assertEqual(m["cn_sc"], "俯视图调度导演")
        self.assertEqual(m["version"], "0.2.2")
        self.assertEqual(m["author"], "REACH AI Video Studio")
        for key in ("desc_tc", "desc_sc", "desc_en"):
            self.assertTrue(m.get(key), f"meta.json 缺 {key}")

    def test_frontmatter_identity(self):
        from app import _parse_frontmatter
        fm, _body = _parse_frontmatter((SKILL_DIR / "SKILL.md").read_text(encoding="utf-8"))
        self.assertEqual(fm["name"], "topdown-blocking")
        # 0.2.2：官方 Skill 規格只允許頂層 name/description/metadata 等鍵
        self.assertEqual(fm["metadata"]["version"], "0.2.2")
        self.assertEqual(fm["metadata"]["title"], "俯視圖調度導演")
        for key in ("version", "title", "namespace"):
            self.assertNotIn(key, fm, f"{key} 須放在 metadata 下")
        self.assertEqual(fm["metadata"]["category"], "分鏡前期")
        self.assertEqual(fm["metadata"]["author"], "REACH AI Video Studio")

    def test_api_searchable_and_cover(self):
        import app as appmod
        c = appmod.app.test_client()
        items = c.get("/api/skills").get_json()["skills"]
        row = next((i for i in items if i["slug"] == "topdown-blocking"), None)
        self.assertIsNotNone(row, "/api/skills 找不到 topdown-blocking")
        self.assertEqual(row["cn"], "俯視圖調度導演")
        self.assertEqual(row["category"], "分鏡前期")
        self.assertEqual(row["cover"], "cover.png")
        self.assertEqual(row["version"], "0.2.2")
        with c.get("/api/skills/topdown-blocking/cover") as r:
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.mimetype, "image/png")
            self.assertGreater(len(r.get_data()), 10000, "封面應為實圖（150KB 級）")

    def test_detail_frontmatter_table_shape(self):
        import app as appmod
        c = appmod.app.test_client()
        d = c.get("/api/skills/topdown-blocking").get_json()
        self.assertEqual(d["frontmatter"]["name"], "topdown-blocking")
        self.assertEqual(d["name"], "topdown-blocking")
        self.assertFalse(d["name_mismatch"])
        self.assertIsInstance(d["frontmatter"], dict)
        self.assertTrue(d["markdown"].startswith("# "), d["markdown"][:50])
        self.assertNotIn("\\", json.dumps(d["frontmatter"], ensure_ascii=False))

    def test_skill_links_resolve(self):
        text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        for rel in set(re.findall(r"\]\(([^)]+\.md)\)", text)):
            self.assertFalse(rel.startswith("references/"),
                             f"頂層化後不得殘留 references/ 連結：{rel}")
            self.assertTrue((SKILL_DIR / rel).is_file(), f"連結目標不存在：{rel}")

    def test_skill_load_does_not_execute_scripts(self):
        import app as appmod
        boom = AssertionError("Skill 載入／列表／詳情不得執行腳本")
        with mock.patch("subprocess.Popen", side_effect=boom), \
                mock.patch("subprocess.run", side_effect=boom), \
                mock.patch("subprocess.call", side_effect=boom), \
                mock.patch("subprocess.check_output", side_effect=boom):
            self.assertIn("topdown-blocking", appmod._skill_dirs())
            c = appmod.app.test_client()
            self.assertEqual(c.get("/api/skills").status_code, 200)
            self.assertEqual(c.get("/api/skills/topdown-blocking").status_code, 200)

    def test_bundled_unittest_suite_passes(self):
        r = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
            cwd=SKILL_DIR, capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0,
                         (r.stdout or "")[-2000:] + (r.stderr or "")[-2000:])
        self.assertIn("OK", (r.stderr or r.stdout or "")[-200:])


if __name__ == "__main__":
    unittest.main()
