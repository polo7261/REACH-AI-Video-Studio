"""背景任務 P0（docs/audit/2026-12-10_background-jobs-asis.md 修訂 v2 §D）：
B3 寫回守衛、R-02 補寫掃描、R-03 鎖內佔位（併發）、R-04 單筆 job 隔離、R-06b 終態不可取消、取消 vs 完成競態。
全部 mock Provider，不連網、不計費。"""
import os
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}


class P0Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"})
        cls.env.start()
        import app as appmod
        from reach_video import store
        cls.appmod, cls.store = appmod, store
        cls.client = appmod.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.multiple(self.store, PROJECTS=Path(self.tmp, "projects"),
                                MEDIA=Path(self.tmp, "media"), JOBS=Path(self.tmp, "jobs"))
        p.start(); self.addCleanup(p.stop)

    def project(self):
        r = self.client.post("/api/projects", json={"idea": "P0"}, headers=H)
        plan = r.get_json()["plan"]
        return plan["id"], plan["shots"][0]["id"]

    def job(self, jid, pid, sid, state="running", **kw):
        j = {"id": jid, "kind": "video", "project_id": pid, "shot_id": sid, "provider": "minimax",
             "model": "MiniMax-H3", "task_id": "t-" + jid, "state": state, "created_at": "2026-12-10 16:00:00", **kw}
        self.store.save_job(j)
        return j

    def set_shot(self, pid, **kw):
        plan = self.store.load_project(pid)
        plan["shots"][0].update(kw)
        self.store.save_project(plan)

    def shot(self, pid):
        return self.store.load_project(pid)["shots"][0]


class WritebackGuardTest(P0Base):
    def test_stale_job_does_not_overwrite(self):
        pid, sid = self.project()
        old = self.job("aaaaaaaaaaa1", pid, sid)
        self.job("aaaaaaaaaaa2", pid, sid)
        self.set_shot(pid, video_job="aaaaaaaaaaa2", status="video_queued")
        self.appmod._job_finish_download("aaaaaaaaaaa1", old, "https://x/v.mp4", b"OLD")
        s = self.shot(pid)
        self.assertIsNone(s.get("video"))                       # 正式影片未被舊任務覆蓋
        self.assertEqual(s["status"], "video_queued")
        self.assertEqual([v["source_job_id"] for v in s["video_versions"]], ["aaaaaaaaaaa1"])  # 但有留版本
        self.assertEqual(self.store.load_job("aaaaaaaaaaa1")["state"], "succeeded")

    def test_current_job_becomes_active(self):
        pid, sid = self.project()
        j = self.job("aaaaaaaaaaa3", pid, sid)
        self.set_shot(pid, video_job="aaaaaaaaaaa3", status="video_queued")
        self.appmod._job_finish_download("aaaaaaaaaaa3", j, "https://x/v.mp4", b"NEW")
        s = self.shot(pid)
        self.assertEqual(s["status"], "video_ready")
        self.assertEqual(s["active_video_version_id"], s["video_versions"][0]["asset_version_id"])
        self.assertTrue((self.appmod.media_dir(pid) / s["video"]).is_file())

    def test_cancelled_then_complete_discarded(self):
        pid, sid = self.project()
        j = self.job("aaaaaaaaaaa4", pid, sid, state="cancelled")
        self.set_shot(pid, video_job="aaaaaaaaaaa4", status="video_queued")
        out = self.appmod._job_finish_download("aaaaaaaaaaa4", j, "https://x/v.mp4", b"X")
        self.assertEqual(out["state"], "cancelled")
        self.assertIsNone(self.shot(pid).get("video"))
        self.assertEqual(list(self.appmod.media_dir(pid).glob("*.mp4")), [])


class RepairScanTest(P0Base):
    def test_succeeded_job_without_shot_writeback_is_repaired(self):
        pid, sid = self.project()
        (self.appmod.media_dir(pid) / "S01-abc123.mp4").write_bytes(b"V")
        self.job("bbbbbbbbbbb1", pid, sid, state="succeeded", video="S01-abc123.mp4")
        self.set_shot(pid, video_job="bbbbbbbbbbb1", status="video_queued", video=None)
        self.assertEqual(self.appmod.repair_video_writebacks(), 1)
        s = self.shot(pid)
        self.assertEqual((s["video"], s["status"]), ("S01-abc123.mp4", "video_ready"))
        self.assertEqual(self.appmod.repair_video_writebacks(), 0)  # 冪等

    def test_repair_skips_superseded_job(self):
        pid, sid = self.project()
        (self.appmod.media_dir(pid) / "S01-old000.mp4").write_bytes(b"V")
        self.job("bbbbbbbbbbb2", pid, sid, state="succeeded", video="S01-old000.mp4")
        self.set_shot(pid, video_job="bbbbbbbbbbb3", status="video_queued")
        self.assertEqual(self.appmod.repair_video_writebacks(), 0)


class ConcurrentSubmitTest(P0Base):
    def test_double_click_creates_one_remote_task(self):
        pid, sid = self.project()
        calls = []

        def slow_create(*a, **k):
            calls.append(1); time.sleep(0.4)
            return {"task_id": f"T{len(calls)}"}
        results = []
        with mock.patch.object(self.appmod.providers, "video_create", side_effect=slow_create):
            def go():
                results.append(self.client.post(f"/api/projects/{pid}/shots/{sid}/video",
                                                json={"provider": "minimax"}, headers=H).status_code)
            ts = [threading.Thread(target=go) for _ in range(2)]
            [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(len(calls), 1)
        self.assertEqual(sorted(results), [200, 409])
        self.assertNotIn("video_pending", self.shot(pid))  # 佔位已釋放

    def test_provider_error_releases_claim(self):
        pid, sid = self.project()
        err = self.appmod.ProviderError("minimax", "boom")
        with mock.patch.object(self.appmod.providers, "video_create", side_effect=err):
            r = self.client.post(f"/api/projects/{pid}/shots/{sid}/video", json={"provider": "minimax"}, headers=H)
        self.assertNotEqual(r.status_code, 200)
        self.assertNotIn("video_pending", self.shot(pid))

    def test_image_claim_is_atomic(self):
        pid, sid = self.project()
        got = []
        ts = [threading.Thread(target=lambda: got.append(self.appmod._image_busy_claim(pid, sid))) for _ in range(4)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(got.count(True), 1)


class JobReadIsolationTest(P0Base):
    def test_non_member_gets_404(self):
        pid, sid = self.project()
        self.job("ccccccccccc1", pid, sid)
        ws = self.appmod.ws
        with self.appmod.app.test_request_context(f"/api/jobs/ccccccccccc1"), \
                mock.patch.object(self.appmod.iam_http, "_dev_anonymous", return_value=False), \
                mock.patch.object(self.appmod, "_project_ws", return_value="w_other"), \
                mock.patch.object(ws, "authorize", side_effect=ws.AuthzError(403, "forbidden")):
            with self.assertRaises(ws.AuthzError) as cm:
                self.appmod.api_job_status("ccccccccccc1")
        self.assertEqual(cm.exception.args[0] if cm.exception.args else None, ws.not_found().args[0])

    def test_unmarked_project_gets_404(self):
        pid, sid = self.project()
        self.job("ccccccccccc2", pid, sid)
        ws = self.appmod.ws
        with self.appmod.app.test_request_context("/api/jobs/ccccccccccc2"), \
                mock.patch.object(self.appmod.iam_http, "_dev_anonymous", return_value=False), \
                mock.patch.object(self.appmod, "_project_ws", return_value=None):
            with self.assertRaises(ws.AuthzError):
                self.appmod.api_job_status("ccccccccccc2")


class CancelTerminalTest(P0Base):
    def test_failed_job_cannot_be_cancelled(self):
        pid, sid = self.project()
        for st in ("failed", "error", "succeeded", "cancelled"):
            jid = {"failed": "ddddddddddd1", "error": "ddddddddddd2", "succeeded": "ddddddddddd3", "cancelled": "ddddddddddd4"}[st]
            self.job(jid, pid, sid, state=st)
            r = self.client.post(f"/api/projects/{pid}/jobs/{jid}/cancel", json={}, headers=H)
            self.assertEqual(r.status_code, 409, st)
            self.assertEqual(self.store.load_job(jid)["state"], st)


if __name__ == "__main__":
    unittest.main()


class FailureReasonTest(P0Base):
    """失敗原因要看得懂：KeyError／逾時／GPU 忙碌轉成中文說明；換來源清掉舊錯誤；轉換冪等。"""
    def test_explain(self):
        ex = self.appmod.explain_failure
        self.assertIn("找不到「local-h3」", ex("'local-h3'", "local-h3"))
        t = ex("[local-h3] 連線失敗：ReadTimeout", "local-h3")
        self.assertIn("逾時", t); self.assertIn("遠端可能仍在生成", t)
        self.assertIn("GPU 正在處理", ex("[local-h3] engine busy", "local-h3"))
        self.assertEqual(ex(t, "local-h3"), t)  # 冪等

    def test_failed_job_records_reason_time_provider(self):
        pid, sid = self.project()
        self.set_shot(pid, video_job="eeeeeeeeeee1", status="video_queued", image="x.png")
        self.job("eeeeeeeeeee1", pid, sid)
        self.appmod._job_apply("eeeeeeeeeee1", {"project_id": pid},
                               {"state": "error", "message": "[minimax] 連線失敗：ConnectionError"})
        s = self.shot(pid)
        self.assertIn("連不上", s["video_error"])
        self.assertEqual(s["video_error_provider"], "minimax")
        self.assertTrue(s["video_error_at"])

    def test_legacy_error_readable_and_cleared_on_provider_change(self):
        pid, sid = self.project()
        self.set_shot(pid, video_error="'local-h3'")
        d = self.client.get(f"/api/projects/{pid}", headers=H).get_json()
        self.assertIn("找不到「local-h3」", d["plan"]["shots"][0]["video_error"])
        self.assertEqual(self.shot(pid)["video_error"], "'local-h3'")  # GET 不寫檔
        r = self.client.patch(f"/api/projects/{pid}/shots/{sid}", json={"video_provider": "minimax"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertNotIn("video_error", self.shot(pid))


class GenDurationTest(P0Base):
    """影片生成耗時：完成時寫 finished_at 與 video_meta.gen_seconds；GET 專案回 video_gen_seconds。"""
    def test_duration_recorded_and_returned(self):
        pid, sid = self.project()
        j = self.job("fffffffffff1", pid, sid)
        j["created_at"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 125))
        self.store.save_job(j)
        self.set_shot(pid, video_job="fffffffffff1", status="video_queued")
        self.appmod._job_finish_download("fffffffffff1", j, "https://x/v.mp4", b"V")
        meta = self.shot(pid)["video_meta"]
        self.assertTrue(120 <= meta["gen_seconds"] <= 135, meta["gen_seconds"])
        self.assertTrue(self.store.load_job("fffffffffff1")["finished_at"])
        d = self.client.get(f"/api/projects/{pid}", headers=H).get_json()
        self.assertEqual(d["plan"]["shots"][0]["video_gen_seconds"], meta["gen_seconds"])

    def test_elapsed_helper(self):
        e = self.appmod._job_elapsed
        self.assertEqual(e({"created_at": "2026-12-10 10:00:00", "finished_at": "2026-12-10 10:02:30"}), 150)
        self.assertIsNone(e({"created_at": "bad"}))


class StuckShotTest(P0Base):
    """重啟把地端任務判中斷後，分鏡不可停在 video_queued（看似排隊卻無進度）。"""
    def test_reconcile_and_get_view(self):
        pid, sid = self.project()
        self.job("abababababab", pid, sid, state="error", message="服務重啟，地端生成已中斷，請重新生成", provider="local-h3")
        self.set_shot(pid, video_job="abababababab", status="video_queued", image="x.png")
        d = self.client.get(f"/api/projects/{pid}", headers=H).get_json()["plan"]["shots"][0]
        self.assertEqual(d["status"], "image_ready")
        self.assertIn("伺服器重新啟動", d["video_error"])
        self.assertEqual(self.shot(pid)["status"], "video_queued")      # GET 不寫檔
        self.assertEqual(self.appmod.reconcile_stuck_shots(), 1)
        self.assertEqual(self.shot(pid)["status"], "image_ready")        # 啟動掃描落盤
        self.assertEqual(self.appmod.reconcile_stuck_shots(), 0)         # 冪等
