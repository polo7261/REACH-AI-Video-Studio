# REACH_DATA_DIR：DATA 目錄可由環境變數指定（commit E）
# 以 subprocess 重載 config 驗證（config 是 module-level 常數，父程序重載會互相污染）。
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

_READ_DATA = (
    "import sys; sys.path.insert(0, {root!r}); "
    "from reach_video import config; "
    "print(config.DATA); "
    "print(config.PROJECTS); "
    "print(config.DATA.is_absolute())"
).format(root=str(ROOT))


def read_data_dir(env_value=None, keep=None):
    env = dict(os.environ)
    env.pop("REACH_DATA_DIR", None)
    if env_value is not None:
        env["REACH_DATA_DIR"] = env_value
    proc = subprocess.run(
        [sys.executable, "-c", _READ_DATA],
        env=env, capture_output=True, text=True, check=True,
    )
    lines = proc.stdout.strip().splitlines()
    return Path(lines[0]), Path(lines[1]), lines[2] == "True"


class TestConfigDataDir(unittest.TestCase):
    def test_default_is_root_data(self):
        """沒設定環境變數 → ROOT/data（行為與舊版完全一致）。"""
        data, projects, is_abs = read_data_dir()
        self.assertEqual(data, ROOT / "data")
        self.assertEqual(projects, ROOT / "data" / "projects")
        self.assertTrue(is_abs)

    def test_env_var_overrides(self):
        """有設定 → 指定的路徑；config 載入即自動建立（含 projects/ jobs/ media/ 子目錄）。"""
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "isolated-data"
            data, projects, _ = read_data_dir(str(target))
            self.assertEqual(data, target.resolve())  # macOS /var → /private/var symlink：兩端都 resolve
            self.assertEqual(projects, target.resolve() / "projects")
            self.assertTrue((target / "projects").is_dir(), "config 載入時應建立 projects/ 子目錄")
            self.assertTrue((target / "jobs").is_dir())
            self.assertTrue((target / "media").is_dir())

    def test_relative_path_resolved_absolute(self):
        """相對路徑 → 轉成絕對路徑（resolve），避免受工作目錄影響。"""
        data, _, is_abs = read_data_dir("relative-data-dir")
        self.assertTrue(is_abs)
        self.assertFalse(data.is_relative_to(ROOT / "data"))

    def test_tilde_expanded(self):
        """~ 開頭 → expanduser 展開。"""
        data, _, is_abs = read_data_dir("~/reach-tmp-data")
        self.assertTrue(is_abs)
        self.assertFalse(str(data).startswith("~"))


if __name__ == "__main__":
    unittest.main()
