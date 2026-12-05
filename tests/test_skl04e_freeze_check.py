"""SKL-04E r6 — N3 補測：Candidate Freeze 各情境。

以拋棄式暫存 git repo 驅動 tools/skl04e_freeze_check.sh：
- 乾淨＋正確 expected → exit 0，FREEZE hash 齊備
- 缺 expected 參數 → exit 1（不得自動批准當下 HEAD）
- 錯誤 expected commit／tree → exit 1（r5 指控：錯誤 Candidate 也 PASS）
- dirty tracked file → exit 1
- staged change → exit 1
- untracked *.py → exit 1（可能影響程式載入）
- untracked `dir/` 內含 .py → exit 1（r5 指控：--porcelain 非遞迴遮蔽目錄內載入面）
- untracked *.log → exit 0（純文件，記錄不擋）
- --post 模式：測試期間 Candidate 被改 commit → exit 1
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

    def _expected(self, tmp):
        sha = self._git(tmp, "rev-parse", "HEAD").strip()
        tree = self._git(tmp, "rev-parse", "HEAD^{tree}").strip()
        return ["--expect-commit", sha, "--expect-tree", tree]

    @staticmethod
    def _git(tmp, *args):
        r = subprocess.run(["git", *args], cwd=tmp, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        return r.stdout

    def _freeze(self, tmp, *extra_args):
        return subprocess.run(["bash", str(FREEZE), str(tmp), *self._expected(tmp), *extra_args],
                              capture_output=True, text=True, timeout=60,
                              encoding="utf-8", errors="replace")

    def test_clean_repo_passes(self):
        tmp = self._repo()
        r = self._freeze(tmp)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("FREEZE head=", r.stdout)
        self.assertIn("FREEZE head_tree=", r.stdout)
        self.assertIn("FREEZE index_tree=", r.stdout)
        head_tree = next(l for l in r.stdout.splitlines() if l.startswith("FREEZE head_tree=")).split("=", 1)[1]
        index_tree = next(l for l in r.stdout.splitlines() if l.startswith("FREEZE index_tree=")).split("=", 1)[1]
        self.assertEqual(head_tree, index_tree)
        self.assertIn("FREEZE mode=pre", r.stdout)

    def test_missing_expected_args_fails(self):
        """r5 指控：只讀當下 HEAD（錯誤 Candidate 也 PASS）——r6 必須強制 expected。"""
        tmp = self._repo()
        r = subprocess.run(["bash", str(FREEZE), str(tmp)],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 1, "缺 expected 參數必須中止")
        self.assertIn("Candidate 必須明確指定", r.stderr)

    def test_wrong_expected_commit_fails(self):
        """r5 指控：錯誤 Candidate（另一個 commit）也 PASS——r6 必須擋。"""
        tmp = self._repo()
        wrong = ["--expect-commit", "0" * 40, "--expect-tree", self._git(tmp, "rev-parse", "HEAD^{tree}").strip()]
        r = subprocess.run(["bash", str(FREEZE), str(tmp), *wrong],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 1, "expected commit 不符必須中止")
        self.assertIn("≠ expected commit", r.stderr)

    def test_wrong_expected_tree_fails(self):
        tmp = self._repo()
        wrong = ["--expect-commit", self._git(tmp, "rev-parse", "HEAD").strip(),
                 "--expect-tree", "0" * 40]
        r = subprocess.run(["bash", str(FREEZE), str(tmp), *wrong],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 1, "expected tree 不符必須中止")
        self.assertIn("tree 不一致", r.stderr)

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

    def test_untracked_python_inside_dir_fails(self):
        """r5 指控：`?? injected_package/` 目錄條目遮蔽其中的 .py——r6 遞迴列舉必須擋。"""
        tmp = self._repo()
        pkg = tmp / "injected_package"
        pkg.mkdir()
        (pkg / "__init__.py").write_text("import sitecustomize\n", encoding="utf-8")
        (pkg / "payload.py").write_text("print('injected')\n", encoding="utf-8")
        r = self._freeze(tmp)
        self.assertEqual(r.returncode, 1, "目錄內的 untracked .py 必須被遞迴偵測")
        self.assertIn("injected_package", r.stderr)

    def test_untracked_log_passes(self):
        tmp = self._repo()
        (tmp / "run.log").write_text("log line\n", encoding="utf-8")
        r = self._freeze(tmp)
        self.assertEqual(r.returncode, 0, "純文件 untracked 不擋")
        self.assertIn("FREEZE untracked_nonloading=1", r.stdout)

    def test_post_mode_detects_midtest_commit_change(self):
        """--post：測試期間 Candidate 被改 commit（HEAD 前進）→ 必須擋。"""
        tmp = self._repo()
        sha = self._git(tmp, "rev-parse", "HEAD").strip()
        tree = self._git(tmp, "rev-parse", "HEAD^{tree}").strip()
        # 模擬測試期間被竄改：新增 commit
        (tmp / "injected.txt").write_text("x\n", encoding="utf-8")
        self._git(tmp, "add", "-A")
        self._git(tmp, "commit", "-qm", "midtest tamper")
        r = subprocess.run(["bash", str(FREEZE), str(tmp),
                            "--expect-commit", sha, "--expect-tree", tree, "--post"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 1, "測後 HEAD 變動必須中止")
        self.assertIn("≠ expected commit", r.stderr)

    def test_post_mode_passes_when_unchanged(self):
        tmp = self._repo()
        r = self._freeze(tmp, "--post")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("FREEZE mode=post", r.stdout)


if __name__ == "__main__":
    unittest.main()
