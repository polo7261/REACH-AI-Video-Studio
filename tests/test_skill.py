import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "skills" / "reach-video"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "skill"
VFX_FIELDS = 11
VFX_COUNT = 18
SECRET_RE = re.compile(r"(sk-[A-Za-z0-9]{16,}|Bearer\s+[A-Za-z0-9._-]{16,})")


def _load(name: str) -> tuple[dict, bool]:
    """回傳 (資料, 是否為正式資料)。正式資料在 skills/reach-video/data/（gitignored 運行時檔）；
    乾淨 checkout 沒有時改用 tests/fixtures/skill/ 的假資料（commit F），讓測試可獨立執行。"""
    real = ROOT / "data" / name
    if real.exists():
        return json.loads(real.read_text("utf-8")), True
    return json.loads((FIXTURES / name).read_text("utf-8")), False


class SkillTest(unittest.TestCase):
    def test_vfx_presets_complete(self):
        data, is_real = _load("vfx_presets.json")
        if is_real:
            self.assertEqual(len(data["presets"]), VFX_COUNT)  # 正式資料的完整度
        self.assertEqual(len(data["fields"]), VFX_FIELDS)
        for pid, preset in data["presets"].items():
            self.assertEqual(list(preset), data["fields"], pid)
            self.assertEqual(len(preset), VFX_FIELDS, pid)
            self.assertTrue(all(str(v).strip() for v in preset.values()), pid)

    def test_capabilities_cover_dimensions(self):
        data, _ = _load("capabilities.json")
        for name in ("flux2-dev", "flux2-turbo", "wan22-i2v"):
            model = data["models"][name]
            for dim in data["dimensions"]:
                self.assertIn(dim, model, f"{name}.{dim}")
        self.assertIn("local-comfy", data["models"])

    def test_skill_links_resolve_and_no_secrets(self):
        skill = (ROOT / "SKILL.md").read_text("utf-8")
        for rel in set(re.findall(r"references/[\w-]+\.md", skill)):
            self.assertTrue((ROOT / rel).is_file(), rel)
        for path in ROOT.rglob("*"):
            if path.is_file():
                self.assertIsNone(SECRET_RE.search(path.read_text("utf-8")), str(path))
        self.assertEqual(len(list((ROOT / "references").glob("*.md"))), 13)


if __name__ == "__main__":
    unittest.main()
