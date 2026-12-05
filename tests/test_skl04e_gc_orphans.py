"""SKL-04E r6 — N11 補測：GC 安全清理各情境（stub docker CLI，不碰真實 Docker）。

以 stub `docker`（PATH 前置）模擬容器清單與狀態，驅動 tools/skl04e_gc_orphans.sh：
- 他人在跑（foreign running）→ 不得刪
- --run-id 指定 running 容器 → 不得刪（r5 指控：繞過狀態檢查）
- 停止但缺 run_id 標籤 → 不得刪（所有權不明）
- 無法辨識狀態 → 不得刪
- 本機 owned exited → 刪除（正向控制）
"""
import json
import os
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GC = ROOT / "tools" / "skl04e_gc_orphans.sh"
HOST = subprocess.run(["uname", "-n"], capture_output=True, text=True).stdout.strip()

# stub docker：以環境變數 GC_STUB_SPEC（JSON）驅動；GC_STUB_REMOVED 記錄被刪 ID
DOCKER_STUB = """#!/usr/bin/env bash
CMD="$1"; shift
case "$CMD" in
  ps)
    python3 -c '
import json, os
spec = json.load(open(os.environ["GC_STUB_SPEC"]))
for c in spec:
    if c.get("owned", True):
        print(c["id"])
'
    ;;
  inspect)
    [ "${1:-}" = "-f" ] && shift
    fmt="${1:-}"; cid="${2:-}"
    GC_STUB_SPEC="$GC_STUB_SPEC" GC_INSPECT_FMT="$fmt" GC_INSPECT_CID="$cid" python3 -c '
import json, os, sys
spec = json.load(open(os.environ["GC_STUB_SPEC"]))
cid = os.environ["GC_INSPECT_CID"]
fmt = os.environ["GC_INSPECT_FMT"]
c = next((x for x in spec if x["id"] == cid), None)
if c is None:
    sys.exit(1)
if "skl04e.host" in fmt:
    print(c.get("host", ""))
elif "skl04e.run_id" in fmt:
    print(c.get("run", ""))
elif "State.Status" in fmt:
    print(c.get("state", "unknown"))
elif ".Name" in fmt:
    print("/" + c["id"] + "-pg")
else:
    print("")
'
    ;;
  rm)
    cid="$1"
    echo "$cid" >> "$GC_STUB_REMOVED"
    exit 0
    ;;
  *)
    exit 0
    ;;
esac
"""


class N11GcOrphansTest(unittest.TestCase):
    def _make_stub(self, containers):
        """containers: [{id, host, run, state}]；回 (stub_dir, removed_log_path)。"""
        tmp = Path(tempfile.mkdtemp(prefix="skl04e-gc-"))
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)]))
        spec = tmp / "spec.json"
        spec.write_text(json.dumps(containers), encoding="utf-8")
        removed = tmp / "removed.log"
        removed.write_text("", encoding="utf-8")
        stub = tmp / "bin"
        stub.mkdir()
        (stub / "docker").write_text(DOCKER_STUB, encoding="utf-8")
        (stub / "docker").chmod(0o755)
        return tmp, spec, removed

    def _run_gc(self, tmp, spec, *gc_args):
        env = dict(os.environ)
        env["PATH"] = f"{tmp / 'bin'}:{env['PATH']}"
        env["GC_STUB_SPEC"] = str(spec)
        env["GC_STUB_REMOVED"] = str(tmp / "removed.log")
        return subprocess.run(["bash", str(GC), *gc_args], capture_output=True,
                              text=True, timeout=60, env=env, encoding="utf-8", errors="replace")

    def _removed_ids(self, removed_log):
        return [l for l in removed_log.read_text(encoding="utf-8").splitlines() if l]

    def test_foreign_running_not_deleted(self):
        tmp, spec, removed = self._make_stub([
            {"id": "aaa", "host": "other-host", "run": "r1", "state": "running"},
        ])
        r = self._run_gc(tmp, spec)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._removed_ids(removed), [], "他人 running 容器不得刪")
        self.assertIn("非本機擁有", r.stdout)

    def test_specified_run_still_running_not_deleted(self):
        """r5 指控：--run-id 繞過狀態檢查——指定 run 的 running 容器必須跳過。"""
        tmp, spec, removed = self._make_stub([
            {"id": "bbb", "host": HOST, "run": "mine", "state": "running"},
        ])
        r = self._run_gc(tmp, spec, "--run-id", "mine")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._removed_ids(removed), [], "--run-id 不得刪 running 容器")
        self.assertIn("running 一律不刪", r.stdout)

    def test_missing_run_id_not_deleted(self):
        tmp, spec, removed = self._make_stub([
            {"id": "ccc", "host": HOST, "run": "", "state": "exited"},
        ])
        r = self._run_gc(tmp, spec)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._removed_ids(removed), [], "缺 run_id（所有權不明）不得刪")
        self.assertIn("所有權不明", r.stdout)

    def test_unknown_state_not_deleted(self):
        tmp, spec, removed = self._make_stub([
            {"id": "ddd", "host": HOST, "run": "r2", "state": "paused"},
        ])
        r = self._run_gc(tmp, spec)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._removed_ids(removed), [], "無法辨識狀態不得刪")

    def test_owned_exited_is_deleted(self):
        """正向控制：本機擁有、已停止的容器 → 刪除。"""
        tmp, spec, removed = self._make_stub([
            {"id": "eee", "host": HOST, "run": "r3", "state": "exited"},
        ])
        r = self._run_gc(tmp, spec)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._removed_ids(removed), ["eee"], "owned exited 應被刪除")
        self.assertIn("GC 完成：刪除 1", r.stdout)

    def test_mixed_scenario_only_safe_deletions(self):
        """混合情境：只刪本機 owned exited；foreign running／缺標籤／unknown 全跳過。"""
        tmp, spec, removed = self._make_stub([
            {"id": "f1", "host": "other-host", "run": "r9", "state": "running"},
            {"id": "f2", "host": HOST, "run": "r9", "state": "running"},
            {"id": "f3", "host": HOST, "run": "", "state": "exited"},
            {"id": "f4", "host": HOST, "run": "r9", "state": "paused"},
            {"id": "f5", "host": HOST, "run": "r9", "state": "exited"},
        ])
        r = self._run_gc(tmp, spec)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._removed_ids(removed), ["f5"],
                         "混合情境只允許刪本機 owned exited 容器")

    def test_run_id_filter_excludes_others(self):
        """--run-id 只做過濾：其他 run 的容器完全不進處理清單。"""
        tmp, spec, removed = self._make_stub([
            {"id": "g1", "host": HOST, "run": "other", "state": "exited"},
            {"id": "g2", "host": HOST, "run": "mine", "state": "exited"},
        ])
        r = self._run_gc(tmp, spec, "--run-id", "mine")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._removed_ids(removed), ["g2"], "--run-id 應過濾掉其他 run")


if __name__ == "__main__":
    unittest.main()
