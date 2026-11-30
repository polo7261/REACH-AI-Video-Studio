"""M1-1：store 跨程序檔案鎖。多個獨立程序對同一專案做「讀 → +1 → 寫」，不得遺失更新。"""
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

WORKER = textwrap.dedent("""
    import sys
    from reach_video import store
    pid, n = sys.argv[1], int(sys.argv[2])
    for _ in range(n):
        with store.project_lock(pid):
            plan = store.load_project(pid)
            plan["counter"] = int(plan.get("counter") or 0) + 1
            store.save_project(plan)
""")


@unittest.skipIf(os.name != "posix", "fcntl 只在 POSIX")
class FileLockTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="reach_flock_")
        self.env = {**os.environ, "REACH_DATA_DIR": self.tmp, "PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1"}
        self.pid = "abcdef0123"
        projects = Path(self.tmp, "projects")
        projects.mkdir(parents=True)
        (projects / f"{self.pid}.json").write_text(json.dumps({"id": self.pid, "counter": 0}), encoding="utf-8")

    def _counter(self):
        return json.loads(Path(self.tmp, "projects", f"{self.pid}.json").read_text(encoding="utf-8"))["counter"]

    def test_multi_process_no_lost_update(self):
        procs, n = 4, 40
        ps = [subprocess.Popen([sys.executable, "-c", WORKER, self.pid, str(n)], env=self.env, cwd=str(ROOT))
              for _ in range(procs)]
        for p in ps:
            self.assertEqual(p.wait(timeout=120), 0)
        self.assertEqual(self._counter(), procs * n)

    def test_reentrant_in_same_thread_does_not_deadlock(self):
        code = textwrap.dedent("""
            from reach_video import store
            with store.project_lock("abcdef0123"):
                with store.project_lock("abcdef0123"):
                    plan = store.load_project("abcdef0123")   # load 內部也會取鎖
                    plan["counter"] = 7
                    store.save_project(plan)                 # save 內部也會取鎖
            print("ok")
        """)
        out = subprocess.run([sys.executable, "-c", code], env=self.env, cwd=str(ROOT),
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self._counter(), 7)

    def test_threads_and_lock_released(self):
        code = textwrap.dedent("""
            import threading
            from reach_video import store
            def run():
                for _ in range(25):
                    with store.project_lock("abcdef0123"):
                        p = store.load_project("abcdef0123"); p["counter"] += 1; store.save_project(p)
            ts = [threading.Thread(target=run) for _ in range(4)]
            [t.start() for t in ts]; [t.join() for t in ts]
            assert not store._FLOCKS, store._FLOCKS   # 全部釋放
        """)
        out = subprocess.run([sys.executable, "-c", code], env=self.env, cwd=str(ROOT),
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self._counter(), 100)


if __name__ == "__main__":
    unittest.main()
