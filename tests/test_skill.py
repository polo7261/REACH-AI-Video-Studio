import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "skills" / "reach-video"
VFX_FIELDS = 11
VFX_COUNT = 18
SECRET_RE = re.compile(r"(sk-[A-Za-z0-9]{16,}|Bearer\s+[A-Za-z0-9._-]{16,})")


class SkillTest(unittest.TestCase):
    def test_vfx_presets_complete(self):
        data = json.loads((ROOT / "data" / "vfx_presets.json").read_text("utf-8"))
        self.assertEqual(len(data["presets"]), VFX_COUNT)
        for pid, preset in data["presets"].items():
            self.assertEqual(list(preset), data["fields"], pid)
            self.assertEqual(len(preset), VFX_FIELDS, pid)
            self.assertTrue(all(str(v).strip() for v in preset.values()), pid)

    def test_capabilities_cover_dimensions(self):
        data = json.loads((ROOT / "data" / "capabilities.json").read_text("utf-8"))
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
