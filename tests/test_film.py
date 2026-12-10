"""Studio ④ 合成成片（POST /api/projects/<pid>/film）。
用 ffmpeg lavfi 現場產生測試片段，不呼叫任何付費 Provider。沒裝 ffmpeg 就跳過。"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}
HAS_FF = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def _clip(path: Path, secs: float, color: str, audio: bool = True, size: str = "640x360"):
    args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"color=c={color}:s={size}:r=30:d={secs}"]
    if audio:
        args += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={secs}", "-shortest"]
    subprocess.run(args + ["-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)


def _probe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "stream=codec_type,width,height,r_frame_rate,sample_rate:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    import json
    return json.loads(out)


class FilmArgsTest(unittest.TestCase):
    def test_cut_total_and_size(self):
        from reach_video import film
        opts = film.normalize_opts({}, has_narration=False)
        items = [{"path": Path(f"/x/{i}.mp4"), "dur": 6.0, "audio": i != 1} for i in range(4)]
        args, total = film.build_args("ffmpeg", items, (1280, 720), opts, None, Path("/x/o.mp4"))
        self.assertAlmostEqual(total, 24.0)
        fc = args[args.index("-filter_complex") + 1]
        self.assertIn("concat=n=4", fc)
        self.assertIn("scale=1280:720", fc)
        self.assertIn("loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000", fc)
        self.assertIn("anullsrc", " ".join(args))  # S01 無音軌補靜音

    def test_xfade_shortens_total(self):
        from reach_video import film
        opts = film.normalize_opts({"transition": "fade", "tdur": 0.5}, has_narration=False)
        items = [{"path": Path(f"/x/{i}.mp4"), "dur": 6.0, "audio": True} for i in range(4)]
        _args, total = film.build_args("ffmpeg", items, (1280, 720), opts, None, Path("/x/o.mp4"))
        self.assertAlmostEqual(total, 22.5)

    def test_opts_defaults(self):
        from reach_video import film
        self.assertEqual(film.normalize_opts({"transition": "bogus"}, True)["transition"], "cut")
        self.assertEqual(film.normalize_opts({}, True)["orig"], "duck")
        self.assertFalse(film.normalize_opts({"narration": True}, False)["narration"])


@unittest.skipUnless(HAS_FF, "需要 ffmpeg")
class FilmApiTest(unittest.TestCase):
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
        self.p = mock.patch.multiple(self.store, PROJECTS=Path(self.tmp, "projects"),
                                     MEDIA=Path(self.tmp, "media"), JOBS=Path(self.tmp, "jobs"))
        self.p.start()
        self.addCleanup(self.p.stop)

    def _project(self, n=3):
        r = self.client.post("/api/projects", json={"idea": "測試成片", "duration": 6 * n}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()["plan"]

    def _attach(self, pid, secs_list, narration=False):
        plan = self.store.load_project(pid)
        mdir = self.appmod.media_dir(pid)
        for i, (shot, secs) in enumerate(zip(plan["shots"], secs_list)):
            name = f"{shot['id']}-v.mp4"
            _clip(mdir / name, secs, ["red", "green", "blue", "white"][i % 4], audio=i != 0)
            shot["video"], shot["status"], shot["duration_seconds"] = name, "video_ready", 2.0
        plan["shots"] = plan["shots"][:len(secs_list)]
        if narration:
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                            "sine=frequency=220:duration=9", str(mdir / "narration-t.mp3")], check=True)
            plan["narration_audio"] = "narration-t.mp3"
        self.store.save_project(plan)

    def test_missing_video_400(self):
        pid = self._project()["id"]
        r = self.client.post(f"/api/projects/{pid}/film", json={}, headers=H)
        self.assertEqual(r.status_code, 400)
        self.assertIn("還沒有影片", r.get_json()["error"])

    def test_compose_cut_with_narration(self):
        pid = self._project()["id"]
        self._attach(pid, [3, 3, 1.5], narration=True)  # 第三鏡不足 2s → 警告
        r = self.client.post(f"/api/projects/{pid}/film", json={"transition": "cut"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        f = r.get_json()["film"]
        self.assertTrue(f["narration"])
        self.assertTrue(any("S03" in w or "只有" in w for w in f["warnings"]))
        self.assertTrue(any("旁白" in w for w in f["warnings"]))
        info = _probe(self.appmod.media_dir(pid) / f["file"])
        v = next(s for s in info["streams"] if s["codec_type"] == "video")
        a = next(s for s in info["streams"] if s["codec_type"] == "audio")
        self.assertEqual((v["width"], v["height"], v["r_frame_rate"]), (1280, 720, "24/1"))
        self.assertEqual(a["sample_rate"], "48000")
        self.assertAlmostEqual(float(info["format"]["duration"]), 5.5, delta=0.2)
        self.assertEqual(self.store.load_project(pid)["film"]["file"], f["file"])

    def test_compose_fade(self):
        pid = self._project()["id"]
        self._attach(pid, [3, 3, 3])
        r = self.client.post(f"/api/projects/{pid}/film", json={"transition": "fade", "tdur": 0.5}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertAlmostEqual(r.get_json()["film"]["duration"], 5.0, delta=0.2)


if __name__ == "__main__":
    unittest.main()


class ShotJobFailedTest(unittest.TestCase):
    """影片任務失敗 → 分鏡不可卡在 video_queued（否則一鍵生成／合成都卡住）。"""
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
        self.p = mock.patch.multiple(self.store, PROJECTS=Path(self.tmp, "projects"),
                                     MEDIA=Path(self.tmp, "media"), JOBS=Path(self.tmp, "jobs"))
        self.p.start()
        self.addCleanup(self.p.stop)

    def test_error_resets_shot(self):
        r = self.client.post("/api/projects", json={"idea": "失敗測試"}, headers=H)
        plan = r.get_json()["plan"]
        pid, sid = plan["id"], plan["shots"][0]["id"]
        plan = self.store.load_project(pid)
        shot = plan["shots"][0]
        shot.update(status="video_queued", video_job="aaaaaaaaaaaa", image="x.png")
        self.store.save_project(plan)
        self.store.save_job({"id": "aaaaaaaaaaaa", "project_id": pid, "shot_id": sid, "provider": "local-h3", "state": "running"})
        self.appmod._job_apply("aaaaaaaaaaaa", {"project_id": pid}, {"state": "error", "message": "engine busy"})
        s = self.store.load_project(pid)["shots"][0]
        self.assertEqual(s["status"], "image_ready")
        self.assertIn("engine busy", s["video_error"])


class ImageBusyTest(ShotJobFailedTest):
    """關鍵影格生成中標記：呼叫期間寫入專案檔、完成／失敗後清除、生成中重送回 409。"""
    def test_error_resets_shot(self):  # 不重跑父類測試
        pass

    def _pid(self):
        r = self.client.post("/api/projects", json={"idea": "產圖測試"}, headers=H)
        plan = r.get_json()["plan"]
        return plan["id"], plan["shots"][0]["id"]

    def test_busy_marker_lifecycle(self):
        import base64
        pid, sid = self._pid()
        seen = {}

        def fake_image(*a, **k):
            seen["busy"] = self.store.load_project(pid)["shots"][0].get("image_busy")
            return {"b64": base64.b64encode(b"\\x89PNG\\r\\n\\x1a\\n" + b"0" * 32).decode()}
        with mock.patch.object(self.appmod.providers, "image", side_effect=fake_image):
            r = self.client.post(f"/api/projects/{pid}/shots/{sid}/image", json={}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertTrue(seen["busy"])
        self.assertNotIn("image_busy", self.store.load_project(pid)["shots"][0])

    def test_busy_blocks_duplicate_and_clears_on_error(self):
        import time as _t
        pid, sid = self._pid()
        plan = self.store.load_project(pid)
        plan["shots"][0]["image_busy"] = _t.time()
        self.store.save_project(plan)
        with mock.patch.object(self.appmod.providers, "image") as m:
            r = self.client.post(f"/api/projects/{pid}/shots/{sid}/image", json={}, headers=H)
            self.assertEqual(r.status_code, 409)
            m.assert_not_called()
        plan = self.store.load_project(pid)
        plan["shots"][0]["image_busy"] = _t.time() - 9999  # 殘留標記過期 → 可重送
        self.store.save_project(plan)
        err = self.appmod.ProviderError("x", "boom")
        with mock.patch.object(self.appmod.providers, "image", side_effect=err):
            r = self.client.post(f"/api/projects/{pid}/shots/{sid}/image", json={}, headers=H)
        self.assertNotEqual(r.status_code, 200)
        self.assertNotIn("image_busy", self.store.load_project(pid)["shots"][0])


class VideoBusyGuardTest(ShotJobFailedTest):
    """同一鏡已有進行中的影片任務 → 409，避免重複任務塞爆地端 GPU 佇列。"""
    def test_error_resets_shot(self):
        pass

    def test_duplicate_video_blocked(self):
        r = self.client.post("/api/projects", json={"idea": "重複送出"}, headers=H)
        plan = r.get_json()["plan"]
        pid, sid = plan["id"], plan["shots"][0]["id"]
        plan = self.store.load_project(pid)
        plan["shots"][0].update(status="video_queued", video_job="bbbbbbbbbbbb")
        self.store.save_project(plan)
        self.store.save_job({"id": "bbbbbbbbbbbb", "project_id": pid, "shot_id": sid, "provider": "local-comfy",
                             "state": "running", "created_at": "x"})
        r = self.client.post(f"/api/projects/{pid}/shots/{sid}/video", json={"provider": "local-comfy"}, headers=H)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json()["code"], "video_busy")


class ActiveVideoJobsTest(ShotJobFailedTest):
    """GET 專案回傳進行中的影片任務；產圖完成不得把 video_queued 蓋回 image_ready。"""
    def test_error_resets_shot(self):
        pass

    def test_active_jobs_listed(self):
        r = self.client.post("/api/projects", json={"idea": "進行中"}, headers=H)
        plan = r.get_json()["plan"]
        pid, sid = plan["id"], plan["shots"][0]["id"]
        plan = self.store.load_project(pid)
        plan["shots"][0].update(status="image_ready", video_job="cccccccccccc")
        self.store.save_project(plan)
        self.store.save_job({"id": "cccccccccccc", "project_id": pid, "shot_id": sid, "provider": "local-h3",
                             "state": "running", "created_at": "2026-12-10 15:01:33"})
        d = self.client.get(f"/api/projects/{pid}", headers=H).get_json()
        self.assertEqual(d["active_video_jobs"][sid]["provider"], "local-h3")
