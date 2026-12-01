"""M2-R2-01（codex r2 複審）：安裝文件的 Python 版本宣稱與依賴需求一致。

- httpx2==2.17.0 需要 Python ≥3.11 → INSTALL.md 最低需求須為 3.11，不得再宣稱 3.10 可用
- M2 升級段須提供「舊 3.10 venv 重建」步驟（-m venv .venv），不是只 pip install
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class InstallDocConsistencyTest(unittest.TestCase):
    def setUp(self):
        self.doc = (ROOT / "INSTALL.md").read_text(encoding="utf-8")

    def test_install_md_requires_python_311(self):
        """最低需求宣稱 3.11（httpx2==2.17.0 需要），不再以 3.10 為最低。"""
        self.assertIn("3.11", self.doc, "INSTALL.md 應宣稱最低 Python 3.11")
        self.assertNotIn("Python 3.10 以上", self.doc,
                         "最低需求仍是 3.10——與 httpx2==2.17.0（需 ≥3.11）矛盾")

    def test_m2_upgrade_has_venv_rebuild_step(self):
        """M2 升級段含 venv 重建指令（舊 3.10 venv 不能只 pip install）。"""
        m = re.search(r"## M2 升級.*?(?=\n## |\Z)", self.doc, re.S)
        self.assertIsNotNone(m, "INSTALL.md 應有「M2 升級」段落")
        self.assertIn("-m venv .venv", m.group(0),
                      "M2 升級段缺 venv 重建步驟（python3.11+ -m venv .venv）")


if __name__ == "__main__":
    unittest.main()
