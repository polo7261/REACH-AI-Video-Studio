"""SKL-05 負向測試腳本的產物寫入紀律（2026-12-07 社長指令 5，回應 G-10 違規）。

契約：
  * 不加 `--write-artifact` 執行 `tools/skl05_negative_tests.py` 時，
    repo 工作樹必須保持乾淨（結果只上 stdout）。
  * 設 `$REACH_DATA_DIR` 時，產物改寫到該目錄，repo 仍必須保持乾淨。

不對 exit code 或案例通過數做斷言——現況 control 會因
`scope.committed` 既有失敗（docs/governance/，a87431a 併入）連坐，
屬 KNOWN_BASE_ISSUE，與本測試驗證的「不寫 repo」無關。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "tools" / "skl05_negative_tests.py"


def _git_status() -> str:
    return subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=True,
    ).stdout


def _run_script(env_extra: dict[str, str], *cli: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k != "REACH_DATA_DIR"}
    env.update(env_extra)
    return subprocess.run(
        [sys.executable, str(SCRIPT), *cli],
        cwd=REPO_ROOT, capture_output=True, text=True, env=env, timeout=300,
    )


def test_default_run_leaves_worktree_clean():
    """不加參數執行時，git status 必須保持乾淨（G-10）。"""
    before = _git_status()
    r = _run_script({}, "--case", "1")  # 單案已足以涵蓋「預設不寫 repo」路徑
    after = _git_status()
    assert after == before, f"工作樹被寫入：\n{after}"
    assert "negative_test_results.json" not in after
    assert "artifact 已更新" not in r.stdout
    assert "artifact 未寫入 repo" in r.stdout


def test_reach_data_dir_write_goes_outside_repo(tmp_path):
    """設 $REACH_DATA_DIR 時，產物寫到該目錄，repo 仍乾淨。"""
    before = _git_status()
    r = _run_script({"REACH_DATA_DIR": str(tmp_path)}, "--case", "1")
    after = _git_status()
    assert after == before, f"工作樹被寫入：\n{after}"
    assert (tmp_path / "skl05" / "generated" / "negative_test_results.json").is_file()
    assert "artifact 已寫入 $REACH_DATA_DIR" in r.stdout
