"""SKL-04E r4 — N3 補測：Candidate Freeze 各情境。

以拋棄式暫存 git repo 驅動 tools/skl04e_freeze_check.sh：
- 乾淨 → exit 0，FREEZE 三個 hash 齊備
- dirty tracked file → exit 1
- staged change → exit 1
- untracked *.py → exit 1（可能影響程式載入）
- untracked *.log → exit 0（純文件，記錄不擋）
"""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FREEZE = ROOT / "tools" / "skl04e_freeze_check.sh"


class N3FreezeCheckTest(unittest.TestCase):
    def _repo(self):
        tmp = Path(tempfile.mkdtemp(prefix="skl04e-freeze-"))
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)]))
        self._git(tmp, "init", "-q")
        self._git(tmp, "config", "user.email", "t@t")
        self._git(tmp, "config", "user.name", "t")
        (tmp / "app.py").write_text("print('hi')\n", encoding="utf-8")
        (tmp / "doc.md").write_text("doc\n", encoding="utf-8")
        self._git(tmp, "add", "-A")
        self._git(tmp, "commit", "-qm", "init")
        return tmp

    @staticmethod
    def _git(tmp, *args):
        r = subprocess.run(["git", *args], cwd=tmp, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        return r.stdout

    def _freeze(self, tmp):
        return subprocess.run(["bash", str(FREEZE), str(tmp)],
                              capture_output=True, text=True, timeout=60,
                              encoding="utf-8", errors="replace")

    def test_clean_repo_passes(self):
        tmp = self._repo()
        r = self._freeze(tmp)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("FREEZE head=", r.stdout)
        self.assertIn("FREEZE head_tree=", r.stdout)
        self.assertIn("FREEZE index_tree=", r.stdout)
        # head tree == index tree（乾淨時三者一致）——比較 hash 值而非整行（含 label）
        head_tree = next(l for l in r.stdout.splitlines() if l.startswith("FREEZE head_tree=")).split("=", 1)[1]
        index_tree = next(l for l in r.stdout.splitlines() if l.startswith("FREEZE index_tree=")).split("=", 1)[1]
        self.assertEqual(head_tree, index_tree)

    def test_dirty_tracked_file_fails(self):
        tmp = self._repo()
        (tmp / "app.py").write_text("print('changed')\n", encoding="utf-8")
        r = self._freeze(tmp)
        self.assertEqual(r.returncode, 1, "dirty tracked file 必須中止")
        self.assertIn("不一致", r.stderr)

    def test_staged_change_fails(self):
        tmp = self._repo()
        (tmp / "app.py").write_text("print('staged')\n", encoding="utf-8")
        self._git(tmp, "add", "app.py")
        r = self._freeze(tmp)
        self.assertEqual(r.returncode, 1, "staged 變更必須中止")
        self.assertIn("staged", r.stderr)

    def test_untracked_python_module_fails(self):
        tmp = self._repo()
        (tmp / "sitecustomize.py").write_text("import os; os.environ['X']='1'\n", encoding="utf-8")
        r = self._freeze(tmp)
        self.assertEqual(r.returncode, 1, "可影響載入的 untracked .py 必須中止")

    def test_untracked_log_passes(self):
        tmp = self._repo()
        (tmp / "run.log").write_text("log line\n", encoding="utf-8")
        r = self._freeze(tmp)
        self.assertEqual(r.returncode, 0, "純文件 untracked 不擋")
        self.assertIn("FREEZE untracked_nonloading=1", r.stdout)


if __name__ == "__main__":
    unittest.main()
