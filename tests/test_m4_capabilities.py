"""M4-1：Model Registry capabilities——模型能力宣告、生成端點 size 預檢（不支援不呼叫 Provider）、
/api/config 提供 ratios/ratio_sizes 供 UI 讀取。"""
import json
import os
import tempfile
import unittest
from unittest import mock

from reach_video import config


class CapabilityHelperTest(unittest.TestCase):
    def test_model_capability_declared_and_undeclared(self):
        # 內建 minimax image-01 有宣告 sizes
        self.assertEqual(config.model_capability("minimax", "image-01", "sizes"),
                         ["1280x720", "720x1280", "1024x1024", "1024x768"])
        # 未宣告的鍵／模型／provider → None（寬鬆）
        self.assertIsNone(config.model_capability("minimax", "image-01", "durations"))
        self.assertIsNone(config.model_capability("minimax", "MiniMax-M2.5", "sizes"))
        self.assertIsNone(config.model_capability("no-such", "x", "sizes"))

    def test_image_size_allowed(self):
        self.assertIsNone(config.image_size_allowed("minimax", "image-01", "1280x720"))
        err = config.image_size_allowed("minimax", "image-01", "1512x648")
        self.assertIsNotNone(err)
        self.assertIn("1512x648", err)
        # 未宣告 → 通過（None）
        self.assertIsNone(config.image_size_allowed("volcano", "doubao-seedream-5-5-261028", "1512x648"))


class CapabilityEndpointTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"})
        cls.env.start()
        import app as appmod
        from reach_video import store
        cls.appmod = appmod
        cls.store = store
        cls.client = appmod.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="reach_m4cap_")
        self.p = mock.patch.multiple(self.store,
                                     PROJECTS=self.store.Path(self.tmp, "projects"),
                                     MEDIA=self.store.Path(self.tmp, "media"),
                                     JOBS=self.store.Path(self.tmp, "jobs"))
        self.p.start()
        self.addCleanup(self.p.stop)
        r = self.client.post("/api/projects", json={"idea": "測試", "title": "M4", "ratio": "4:3"},
                             headers=self.H)
        self.plan = r.get_json()["plan"]
        self.pid = self.plan["id"]
        self.calls = []
        # mock 計數器：任何 Provider 圖片呼叫都記錄（驗收：不支援的 size 呼叫數＝0）；
        # 回 b64（免 download）
        import base64 as _b64

        def _fake_image(*a, **k):
            self.calls.append((a, k))
            return {"b64": _b64.b64encode(b"\x89PNG fake").decode()}
        self.img = mock.patch.object(self.appmod.providers, "image", side_effect=_fake_image)
        self.img.start()
        self.addCleanup(self.img.stop)
        # 測試用 provider：宣告 sizes 只有 1280x720（ratio=4:3 → 1024x768 會被擋）
        self.capp = mock.patch.dict(config.PROVIDERS, {"cap-test": {
            "scope": "cloud", "name": "Cap 測試", "base_url": "http://x", "kind": "openai-compatible",
            "key_env": "CAP_TEST_KEY",
            "models": [{"id": "m1", "kind": "image", "status": "ok",
                        "capabilities": {"sizes": ["1280x720"]}}]}})
        self.capp.start()
        self.addCleanup(self.capp.stop)

    def test_shot_image_unsupported_size_422_no_provider_call(self):
        sid = self.plan["shots"][0]["id"]
        r = self.client.post(f"/api/projects/{self.pid}/shots/{sid}/image",
                             json={"provider": "cap-test", "model": "m1"}, headers=self.H)
        self.assertEqual(r.status_code, 422, r.get_json())
        self.assertEqual(r.get_json()["code"], "unsupported_capability")
        self.assertIn("1024x768", r.get_json()["error"])
        self.assertEqual(self.calls, [], "不支援的 size 不得呼叫 Provider")

    def test_shot_image_declared_size_passes_precheck(self):
        self.appmod.save_project({**self.appmod.load_project(self.pid), "ratio": "16:9"})
        sid = self.plan["shots"][0]["id"]
        r = self.client.post(f"/api/projects/{self.pid}/shots/{sid}/image",
                             json={"provider": "cap-test", "model": "m1"}, headers=self.H)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(len(self.calls), 1)

    def test_undeclared_model_permissive(self):
        # 未宣告 capabilities 的模型：任何 size 都過預檢（寬鬆預設）
        sid = self.plan["shots"][0]["id"]
        r = self.client.post(f"/api/projects/{self.pid}/shots/{sid}/image",
                             json={"provider": "volcano",
                                   "model": "doubao-seedream-5-5-261028"}, headers=self.H)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(len(self.calls), 1)

    def test_config_exposes_ratios_and_sizes(self):
        r = self.client.get("/api/config", headers=self.H)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True)[:200])
        body = r.get_json()
        self.assertIn("21:9", body["ratios"])
        self.assertEqual(body["ratio_sizes"]["16:9"], "1280x720")
        # 模型清單含 capabilities（UI 能力驅動的資料來源）
        minimax = next(p for p in body["providers"] if p["id"] == "minimax")
        mm = next(m for m in minimax["models"] if m["id"] == "image-01")
        self.assertIn("sizes", mm["capabilities"])
