"""角色設定圖生成中標記：呼叫期間寫入 cast_pending、成功與新角色同一次寫入清除、失敗也清除。"""
import base64
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


class CastBusyTest(unittest.TestCase):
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
        self.pid = self.client.post("/api/projects", json={"idea": "角色測試"}, headers=H).get_json()["plan"]["id"]

    def test_pending_visible_during_generation_and_cleared(self):
        seen = {}

        def fake(*a, **k):
            seen["pending"] = self.store.load_project(self.pid).get("cast_pending")
            return PNG, ""
        with mock.patch.object(self.appmod, "_image_bytes", side_effect=fake):
            r = self.client.post(f"/api/projects/{self.pid}/characters",
                                 json={"name": "少年小宇", "description": "19歲高中生"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(seen["pending"][0]["name"], "少年小宇")
        self.assertTrue(seen["pending"][0]["started_at"])
        plan = self.store.load_project(self.pid)
        self.assertNotIn("cast_pending", plan)
        self.assertEqual(plan["cast"][0]["name"], "少年小宇")

    def test_failure_clears_pending(self):
        err = self.appmod.ProviderError("x", "boom")
        with mock.patch.object(self.appmod, "_image_bytes", side_effect=err):
            r = self.client.post(f"/api/projects/{self.pid}/characters",
                                 json={"name": "A", "description": "B"}, headers=H)
        self.assertEqual(r.status_code, 502)
        self.assertNotIn("cast_pending", self.store.load_project(self.pid))

    def test_regenerate_marks_and_clears(self):
        with mock.patch.object(self.appmod, "_image_bytes", return_value=(PNG, "")):
            self.client.post(f"/api/projects/{self.pid}/characters", json={"name": "A", "description": "B"}, headers=H)
        seen = {}

        def fake(*a, **k):
            seen["p"] = self.store.load_project(self.pid).get("cast_pending")
            return PNG, ""
        with mock.patch.object(self.appmod, "_image_bytes", side_effect=fake):
            r = self.client.post(f"/api/projects/{self.pid}/characters/C1/regenerate", json={}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual((seen["p"][0]["kind"], seen["p"][0]["cid"]), ("regen", "C1"))
        self.assertNotIn("cast_pending", self.store.load_project(self.pid))


if __name__ == "__main__":
    unittest.main()


class ModerationReasonTest(unittest.TestCase):
    def test_sensitive_text_explained(self):
        os.environ.setdefault("APP_ENV", "development")
        import app as appmod
        t = appmod.explain_failure("[volcano-plan] The request failed because the input text may contain sensitive information. Request id: x", "volcano-plan")
        self.assertIn("內容審核未通過", t)
        self.assertEqual(appmod.explain_failure(t, "volcano-plan"), t)
