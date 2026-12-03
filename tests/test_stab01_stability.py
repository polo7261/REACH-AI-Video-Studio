"""STAB-01：10 人同時使用的穩定性修正。

- 地端 GPU 生成有並行上限（預設 1），排隊期間取消不佔 GPU
- 服務重啟後，中斷的地端 job 標為 error；雲端 job 不動
- 資料庫連線逾時（預設 5 秒）
"""
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import app as appmod
from reach_video import store
from reach_video.iam import db


def _write(d: Path, jid: str, **kw):
    (d / f"{jid}.json").write_text(json.dumps({"id": jid, **kw}), encoding="utf-8")


class RecoverOrphanTest(unittest.TestCase):
    def test_only_local_active_jobs_marked_error(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            _write(d, "a", state="running", task_id="local-1234")
            _write(d, "b", state="queued", task_id="local-5678")
            _write(d, "c", state="running", task_id="remote-task")  # 雲端：不動
            _write(d, "e", state="succeeded", task_id="local-9")    # 終態：不動
            (d / "broken.json").write_text("{", encoding="utf-8")   # 壞檔：略過
            with mock.patch.object(store, "JOBS", d):
                self.assertEqual(appmod.recover_orphan_local_jobs(), 2)
            st = {p.stem: json.loads(p.read_text())["state"] for p in d.glob("*.json") if p.stem != "broken"}
            self.assertEqual(st, {"a": "error", "b": "error", "c": "running", "e": "succeeded"})
            self.assertEqual(json.loads((d / "a.json").read_text())["message"], appmod.ORPHAN_LOCAL_JOB_MESSAGE)


class GpuSlotTest(unittest.TestCase):
    def test_default_single_slot(self):
        self.assertEqual(appmod.LOCAL_GPU_CONCURRENCY, 1)

    def test_local_generation_serialized(self):
        active, peak, lock = [0], [0], threading.Lock()

        def fake_gen(*a, **k):
            with lock:
                active[0] += 1
                peak[0] = max(peak[0], active[0])
            time.sleep(0.05)
            with lock:
                active[0] -= 1
            raise RuntimeError("stop")  # 走失敗路徑，不需真實下載

        with mock.patch.object(appmod.providers, "local_wan_generate", side_effect=fake_gen), \
             mock.patch.object(appmod, "_job_still_active", return_value=True), \
             mock.patch.object(appmod, "project_lock"), \
             mock.patch.object(appmod, "load_job", side_effect=FileNotFoundError):
            ts = [threading.Thread(target=appmod._local_wan_worker,
                                   args=({"id": f"j{i}"}, "p", "s", "x", 5, "16:9", "local-wan"))
                  for i in range(3)]
            for t in ts:
                t.start()
            for t in ts:
                t.join(5)
        self.assertEqual(peak[0], 1)

    def test_cancelled_while_queued_skips_gpu(self):
        with mock.patch.object(appmod.providers, "local_wan_generate") as gen, \
             mock.patch.object(appmod, "_job_still_active", return_value=False):
            appmod._local_wan_worker({"id": "j"}, "p", "s", "x", 5, "16:9", "local-wan")
        gen.assert_not_called()


class DbTimeoutTest(unittest.TestCase):
    def test_connect_timeout_passed(self):
        with mock.patch.object(db, "url", return_value="postgresql://x"), \
             mock.patch.object(db.psycopg, "connect", side_effect=RuntimeError("stop")) as c:
            with self.assertRaises(RuntimeError):
                with db.tx():
                    pass
        self.assertEqual(c.call_args.kwargs["connect_timeout"], db.CONNECT_TIMEOUT)
        self.assertEqual(db.CONNECT_TIMEOUT, 5)


if __name__ == "__main__":
    unittest.main()
