"""M4：雲端額度不足偵測與提醒（規格 §9）。

全部離線：Provider 以 mock 取代，不呼叫任何真實付費 API；
資料一律落在 REACH_DATA_DIR 暫存目錄（model_status.json／projects／jobs 皆 patch）。
"""
import base64
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from reach_video import config, providers, quota


class ClassifierTest(unittest.TestCase):
    """§9.1 分類器單元測試（無網路）。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="reach_m4q_")
        self.p = mock.patch.dict(os.environ, {"REACH_DATA_DIR": self.tmp})
        self.p.start()
        self.addCleanup(self.p.stop)

    def _err(self, provider="p", msg="x", code=None, meta=None):
        return providers.ProviderError(provider, msg, code, meta)

    def test_classify_http_402(self):
        self.assertEqual(quota.classify(self._err(code=402)), quota.QUOTA_EXHAUSTED)

    def test_classify_openai_insufficient_quota(self):
        e = self._err(code=429, meta={"http_status": 429, "code": "insufficient_quota"})
        self.assertEqual(quota.classify(e), quota.QUOTA_EXHAUSTED)

    def test_classify_rate_limit_not_quota(self):
        e = self._err(code=429, meta={"http_status": 429, "code": "rate_limit_exceeded"})
        self.assertEqual(quota.classify(e), quota.RATE_LIMITED)

    def test_classify_minimax_base_resp(self):
        """MiniMax status_code 走可設定表（Q2：預設留空 → 關鍵字後備仍判得出來）。"""
        cfg = Path(self.tmp) / "quota_codes.json"
        cfg.write_text(json.dumps({"minimax_status_code": {"quota": [1004]}}), encoding="utf-8")
        e = self._err(code=1004, meta={"status_code": 1004, "status_msg": "insufficient balance"})
        self.assertEqual(quota.classify(e), quota.QUOTA_EXHAUSTED)

    def test_classify_minimax_default_table_empty_falls_back(self):
        e = self._err(code=9999, meta={"status_code": 9999, "status_msg": "余额不足"})
        self.assertEqual(quota.classify(e), quota.QUOTA_EXHAUSTED)

    def test_classify_text_fallback(self):
        self.assertEqual(quota.classify_message("余额不足"), quota.QUOTA_EXHAUSTED)
        self.assertEqual(quota.classify(self._err(msg="balance not enough")), quota.QUOTA_EXHAUSTED)

    def test_classify_model_not_open(self):
        self.assertEqual(quota.classify_message("ModelNotOpen: model not activated"),
                         quota.NOT_PROVISIONED)
        self.assertEqual(quota.classify_message("UnsupportedModel 套餐不含"), quota.NOT_PROVISIONED)

    def test_classify_other(self):
        self.assertEqual(quota.classify(self._err(code=500)), quota.OTHER)

    def test_quota_like_compat(self):
        self.assertTrue(providers._quota_like("insufficient_quota"))
        self.assertTrue(providers._quota_like("額度不足"))
        self.assertFalse(providers._quota_like("connection reset"))

    def test_rate_limited_429_without_quota_words(self):
        self.assertEqual(quota.classify_message("HTTP 429 too many requests"), quota.RATE_LIMITED)

    def test_example_table_loaded_when_data_missing(self):
        """資料夾無 quota_codes.json → 自動讀 config/quota_codes.example.json 當預設。"""
        self.assertFalse((Path(self.tmp) / "quota_codes.json").exists())
        codes, _mm = quota._table()
        # 範例檔內的條目（與內建預設互補的也必須進來；此處驗證範例檔被實際讀到）
        example = json.loads(quota.example_codes_path().read_text(encoding="utf-8"))
        for group in ("quota", "not_provisioned", "rate_limited"):
            for c in example.get(group) or []:
                self.assertIn(c, codes[group], f"範例檔的 {c} 未被載入")

    def test_both_tables_missing_falls_back_to_keywords(self):
        """兩個對照表都不存在 → 只剩內建預設，再落到關鍵字後備（仍判得出額度不足）。"""
        with mock.patch.object(quota, "example_codes_path", return_value=Path(self.tmp) / "nope.json"):
            codes, _mm = quota._table()
            self.assertEqual(codes["quota"], list(quota.DEFAULT_CODES["quota"]))
            self.assertEqual(quota.classify(self._err(msg="insufficient balance")), quota.QUOTA_EXHAUSTED)
            self.assertEqual(quota.classify(self._err(msg="allocation_quota_exhausted")), quota.QUOTA_EXHAUSTED)


class StatusRecordTest(unittest.TestCase):
    """§9.2 偵測與記錄（Mock，無網路）＋ §9.3 相容。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="reach_m4q_status_")
        self.status = Path(self.tmp) / "model_status.json"
        self.p = mock.patch.object(config, "STATUS_PATH", self.status)
        self.p.start()
        self.addCleanup(self.p.stop)
        # 2026-12-09 事故修正：本類不碰 DB，但 providers.image 經 preauth gate（shadow）
        # 會寫 generation_requests——DATABASE_URL 清空 → gate no-op，不得污染環境指向的 DB
        self.dbp = mock.patch.dict(os.environ, {"DATABASE_URL": ""})
        self.dbp.start()
        self.addCleanup(self.dbp.stop)

    def _rec(self):
        if not self.status.is_file():
            return {}
        return json.loads(self.status.read_text(encoding="utf-8"))

    def test_mark_gen_records_quota_with_time(self):
        def boom(*a, **k):
            raise providers.ProviderError("volcano", "insufficient_quota", 402, {"http_status": 402})

        with mock.patch.object(providers, "_post", side_effect=boom):
            with self.assertRaises(providers.ProviderError):
                providers.image("volcano", "m1", "p")
        rec = self._rec()["volcano/m1"]
        self.assertEqual(rec["status"], "quota")
        self.assertEqual(rec["kind"], quota.QUOTA_EXHAUSTED)
        self.assertTrue(rec["at"])
        self.assertIsNone(rec["cleared_at"])

    def test_mark_gen_not_provisioned_recorded(self):
        def boom(*a, **k):
            raise providers.ProviderError("volcano", "ModelNotOpen", 400, {"code": "ModelNotOpen"})

        with mock.patch.object(providers, "_post", side_effect=boom):
            with self.assertRaises(providers.ProviderError):
                providers.image("volcano", "m2", "p")
        self.assertEqual(self._rec()["volcano/m2"]["kind"], quota.NOT_PROVISIONED)

    def test_rate_api_unchanged(self):
        """一般錯誤（非額度）不寫 quota 紀錄。"""
        def boom(*a, **k):
            raise providers.ProviderError("volcano", "server error", 500)

        with mock.patch.object(providers, "_post", side_effect=boom):
            with self.assertRaises(providers.ProviderError):
                providers.image("volcano", "m3", "p")
        self.assertNotIn("volcano/m3", self._rec())

    def test_apply_status_backward_compat(self):
        """舊格式（只有 status/note）可讀；cleared_at 已寫者不再套 quota。"""
        self.status.write_text(json.dumps({
            "a/old": {"status": "quota", "note": "舊資料"},
            "a/cleared": {"status": "quota", "note": "x", "cleared_at": "2026-12-07T10:00:00+08:00"},
        }), encoding="utf-8")
        registry = {"a": {"models": [{"id": "old", "kind": "image", "status": "untested"},
                                    {"id": "cleared", "kind": "image", "status": "untested"}]}}
        with mock.patch.dict(config.PROVIDERS, registry, clear=False):
            config.apply_status()
            self.assertEqual(config.PROVIDERS["a"]["models"][0]["status"], "quota")
            self.assertEqual(config.PROVIDERS["a"]["models"][1]["status"], "untested")


class StatusConcurrencyTest(unittest.TestCase):
    """R2：model_status.json 寫入加 fcntl.flock（多執行緒不互相覆蓋）。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="reach_m4q_lock_")
        self.p = mock.patch.object(config, "STATUS_PATH", Path(self.tmp) / "model_status.json")
        self.p.start()
        self.addCleanup(self.p.stop)

    def test_concurrent_marks_keep_all_keys(self):
        n = 24

        def work(i):
            config.mark_model("p", f"m{i}", "quota", kind="quota_exhausted")

        ts = [threading.Thread(target=work, args=(i,)) for i in range(n)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        d = json.loads((Path(self.tmp) / "model_status.json").read_text(encoding="utf-8"))
        self.assertEqual(len([k for k in d if k.startswith("p/m")]), n, "不得有寫入遺失")

    def test_clear_quota(self):
        config.mark_model("p", "m", "quota", kind="quota_exhausted")
        rec = config.clear_quota("p", "m", by="manual")
        self.assertEqual(rec["status"], "untested")
        self.assertEqual(rec["cleared_by"], "manual")
        self.assertTrue(rec["cleared_at"])


class VoiceCloneQuotaTest(unittest.TestCase):
    """§9.2：voices.clone 額度不足 → 寫入 model_status（mock requests.post 的 upload／clone 兩次呼叫）。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="reach_m4q_voice_")
        self.status = Path(self.tmp) / "model_status.json"
        self.p = mock.patch.object(config, "STATUS_PATH", self.status)
        self.p.start()
        self.addCleanup(self.p.stop)
        from reach_video import voices

        self.voices = voices
        self.posts = mock.patch.object(voices.requests, "post")
        self.mpost = self.posts.start()
        self.addCleanup(self.posts.stop)
        # 同 StatusRecordTest：clone 經 preauth gate（shadow）——清空 DATABASE_URL 防 DB 污染
        self.dbp = mock.patch.dict(os.environ, {"DATABASE_URL": ""})
        self.dbp.start()
        self.addCleanup(self.dbp.stop)
        # clone() 先要 _auth()（缺金鑰會在打 API 前就拋錯）→ 給測試用假金鑰（只存 process 記憶體）
        self.pk = mock.patch.dict(os.environ, {"MINIMAX_API_KEY": "test-key"})
        self.pk.start()
        self.addCleanup(self.pk.stop)

    def _resp(self, body):
        r = mock.Mock()
        r.json.return_value = body
        return r

    def test_clone_quota_writes_model_status(self):
        # upload 成功；clone 回 MiniMax 額度錯誤（HTTP 200 但 base_resp.status_code ≠ 0）
        self.mpost.side_effect = [
            self._resp({"file": {"file_id": "f1"}, "base_resp": {"status_code": 0}}),
            self._resp({"base_resp": {"status_code": 1008, "status_msg": "余额不足"}}),
        ]
        with self.assertRaises(self.voices.VoiceError):
            self.voices.clone(b"RIFF", "a.mp3", "voice_abc123", created_by=1)
        self.assertEqual(self.mpost.call_count, 2, "upload＋clone 各一次")
        rec = json.loads(self.status.read_text(encoding="utf-8"))["minimax/speech-2.5-hd-preview"]
        self.assertEqual(rec["status"], "quota")
        self.assertEqual(rec["kind"], quota.QUOTA_EXHAUSTED)
        self.assertTrue(rec["at"])

    def test_clone_other_error_not_recorded(self):
        """非額度錯誤（模型不存在等）不得被記成額度不足。"""
        self.mpost.side_effect = [
            self._resp({"file": {"file_id": "f1"}, "base_resp": {"status_code": 0}}),
            self._resp({"base_resp": {"status_code": 2013, "status_msg": "invalid params"}}),
        ]
        with self.assertRaises(self.voices.VoiceError):
            self.voices.clone(b"RIFF", "a.mp3", "voice_abc123", created_by=1)
        self.assertFalse(self.status.is_file() and "minimax/speech-2.5-hd-preview" in self.status.read_text(encoding="utf-8"))


class EndpointTest(unittest.TestCase):
    """§9.2／§9.3：生成端點不建殘缺 job、回額度專屬碼；quota-clear。"""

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
        self.tmp = tempfile.mkdtemp(prefix="reach_m4q_api_")
        self.status = Path(self.tmp) / "model_status.json"
        self.p = mock.patch.multiple(
            self.store,
            PROJECTS=Path(self.tmp, "projects"),
            MEDIA=Path(self.tmp, "media"),
            JOBS=Path(self.tmp, "jobs"),
        )
        self.p.start()
        self.addCleanup(self.p.stop)
        self.ps = mock.patch.object(config, "STATUS_PATH", self.status)
        self.ps.start()
        self.addCleanup(self.ps.stop)
        r = self.client.post("/api/projects", json={"idea": "測試", "title": "Q", "ratio": "16:9"},
                             headers=self.H)
        self.plan = r.get_json()["plan"]
        self.pid = self.plan["id"]
        self.sid = self.plan["shots"][0]["id"]

    def _quota_boom(self, *a, **k):
        raise providers.ProviderError("volcano", "insufficient_quota", 402,
                                      {"http_status": 402, "code": "insufficient_quota"})

    def test_shot_image_quota_402(self):
        # 走真實 image() → _post 拋額度錯 → _mark_gen 自動記錄（不是直接 mock image 跳過記錄層）
        with mock.patch.object(self.appmod.providers, "_post", side_effect=self._quota_boom):
            r = self.client.post(f"/api/projects/{self.pid}/shots/{self.sid}/image",
                                 json={"provider": "volcano", "model": "doubao-x"}, headers=self.H)
        self.assertEqual(r.status_code, 402, r.get_data(as_text=True))
        body = r.get_json()
        self.assertEqual(body["code"], "quota_exhausted")
        self.assertIn("額度不足，請儲值", body["error"])
        self.assertNotIn("url", body)
        # M4 §9.2：model_status 有時間
        self.assertTrue(json.loads(self.status.read_text(encoding="utf-8"))["volcano/doubao-x"]["at"])

    def test_shot_video_quota_no_job(self):
        with mock.patch.object(self.appmod.providers, "video_create", side_effect=self._quota_boom):
            r = self.client.post(f"/api/projects/{self.pid}/shots/{self.sid}/video",
                                 json={"provider": "volcano"}, headers=self.H)
        self.assertEqual(r.status_code, 402, r.get_data(as_text=True))
        self.assertEqual(r.get_json()["code"], "quota_exhausted")
        jobs = Path(self.tmp, "jobs")
        self.assertFalse(jobs.exists() and any(jobs.iterdir()), "額度不足不得建立 job")

    def test_canvas_video_quota_no_node_error(self):
        # 建 canvas 影片節點
        plan = self.appmod.load_project(self.pid)
        plan["canvas"] = {"nodes": [{"id": "N1", "kind": "video", "title": "v", "x": 0, "y": 0,
                                     "prompt": "p", "model": "doubao-seedance-2-5-flash-261115",
                                     "mode": "t2v", "params": {"ratio": "16:9", "duration": 5}}],
                          "edges": []}
        self.appmod.save_project(plan)
        with mock.patch.object(self.appmod.providers, "video_create", side_effect=self._quota_boom):
            r = self.client.post(f"/api/projects/{self.pid}/canvas/run", json={"node_id": "N1"}, headers=self.H)
        self.assertEqual(r.status_code, 402, r.get_data(as_text=True))
        node = self.appmod.load_project(self.pid)["canvas"]["nodes"][0]
        self.assertNotEqual(node.get("status"), "error", "額度不足不得標成一般錯誤")
        self.assertFalse(node.get("job_id"))
        jobs = Path(self.tmp, "jobs")
        self.assertFalse(jobs.exists() and any(jobs.iterdir()), "額度不足不得建立 job")

    def test_config_exposes_quota_at(self):
        config.mark_model("volcano", "doubao-seedream-5-5-261028", "quota",
                          kind="quota_exhausted", note="額度不足，請儲值")
        body = self.client.get("/api/config", headers=self.H).get_json()
        prov = next(p for p in body["providers"] if p["id"] == "volcano")
        m = next(m for m in prov["models"] if m["id"] == "doubao-seedream-5-5-261028")
        self.assertEqual(m["quota_kind"], "quota_exhausted")
        self.assertTrue(m["quota_at"])

    def test_quota_clear(self):
        config.mark_model("volcano", "doubao-seedream-5-5-261028", "quota", kind="quota_exhausted")
        r = self.client.post("/api/models/volcano/doubao-seedream-5-5-261028/quota-clear", headers=self.H)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        body = self.client.get("/api/config", headers=self.H).get_json()
        prov = next(p for p in body["providers"] if p["id"] == "volcano")
        m = next(m for m in prov["models"] if m["id"] == "doubao-seedream-5-5-261028")
        self.assertEqual(m["status"], "untested")
        self.assertTrue(m["quota_cleared_at"])

    def test_quota_clear_unknown_model_404(self):
        r = self.client.post("/api/models/volcano/nope/quota-clear", headers=self.H)
        self.assertEqual(r.status_code, 404)

    def test_quota_codes_endpoint(self):
        r = self.client.get("/api/settings/quota-codes", headers=self.H)
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertIn("insufficient_quota", body["codes"]["quota"])


if __name__ == "__main__":
    unittest.main()
