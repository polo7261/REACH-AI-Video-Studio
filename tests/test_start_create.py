"""START-01：首頁「開始創作」——P0 立即回應＋冪等、P1 背景 script job、P2 專案生命週期。

全部 Mock Provider（providers.chat 以 mock 取代），不連網、不計費、不寫正式 data/：
store 的 PROJECTS／JOBS／MEDIA 與 idempotency.IDEM_ROOT 一律 patch 到暫存目錄
（比照 tests/test_bgjobs_p0.py 手法）。
"""
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}

LLM_SCRIPT = json.dumps({
    "elements": ["鹽酥雞攤", "霓虹招牌"],
    "beats": [{"beat": "建立", "description": "入夜"}],
    "shots": [{"beat": "建立", "framing": "wide", "camera": "drone", "action": "a", "lighting": "neon",
               "positive_prompt": "night market aerial", "character_ids": []},
              {"beat": "結局", "framing": "close", "camera": "locked", "action": "b", "lighting": "warm",
               "positive_prompt": "fried chicken close up", "character_ids": []}],
    "narration": "夜色降臨。",
    "title": "夜市微光",
}, ensure_ascii=False)


class StartBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"})
        cls.env.start()
        import app as appmod
        from reach_video import store
        from reach_video.services import idempotency
        cls.appmod, cls.store, cls.idem = appmod, store, idempotency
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
        i = mock.patch.object(self.idem, "IDEM_ROOT", Path(self.tmp, "idempotency"))
        i.start(); self.addCleanup(i.stop)

    def create(self, key=None, **body):
        headers = dict(H)
        if key is not None:
            headers["Idempotency-Key"] = key
        payload = {"idea": body.pop("idea", "一個人走進暗黑森林，感受難以置信"), **body}
        return self.client.post("/api/projects", json=payload, headers=headers)

    def pids(self):
        return [p["id"] for p in self.store.list_projects()]

    def wait_job(self, jid, states=("succeeded", "error", "failed"), timeout=10.0):
        """等背景 script worker 收斂到終態（daemon thread；避免 dirty tmpdir）。"""
        deadline = time.time() + timeout
        job = {}
        while time.time() < deadline:
            try:
                job = self.store.load_job(jid)
            except (FileNotFoundError, ValueError):
                time.sleep(0.02); continue
            if job.get("state") in states:
                return job
            time.sleep(0.02)
        return job


class NoLLMAtCreateTest(StartBase):
    """§4.1：建立專案不呼叫 LLM——providers.chat mock 成 raise，仍 200、title_source=cut。"""

    def test_create_does_not_call_chat(self):
        with mock.patch.dict(os.environ, {"REACH_AI_TITLE": "1"}), \
                mock.patch.object(self.appmod.providers, "chat", side_effect=AssertionError("LLM 不得在建立時呼叫")):
            r = self.create()
        self.assertEqual(r.status_code, 200, r.get_json())
        plan = r.get_json()["plan"]
        self.assertEqual((plan["title_source"], plan["title_auto"]), ("cut", True))
        self.assertEqual(plan["title"], "一個人走進暗黑森林")  # _auto_title 截句（遇標點即止）
        self.assertEqual(len(self.pids()), 1)

    def test_user_title_source(self):
        r = self.create(title="我的片名")
        plan = r.get_json()["plan"]
        self.assertEqual((plan["title"], plan["title_source"]), ("我的片名", "user"))
        self.assertNotIn("title_auto", plan)


class CreateIdempotencyTest(StartBase):
    """§4.2：同鍵重送／並發只建一個；同鍵不同內容 409；沒帶鍵行為不變。"""

    def test_same_key_five_times_one_project(self):
        r1 = self.create(key="k-same-1")
        self.assertEqual(r1.status_code, 200)
        pid = r1.get_json()["plan"]["id"]
        for _ in range(4):
            r = self.create(key="k-same-1")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.get_json()["plan"]["id"], pid)  # 回第一次的 plan
        self.assertEqual(len(self.pids()), 1)

    def test_concurrent_same_key_one_project(self):
        results = []

        def go():
            results.append(self.create(key="k-conc-1").status_code)
        ts = [threading.Thread(target=go) for _ in range(2)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(len(self.pids()), 1)  # 不變式：只建一個專案
        # 輸者拿回同一個 plan（200），或看到 pending 409（client 會重試）
        self.assertIn(sorted(results), ([200, 200], [200, 409]))

    def test_same_key_different_content_409(self):
        self.create(key="k-mix", idea="第一個故事")
        r = self.create(key="k-mix", idea="第二個故事")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json().get("code"), "idempotency_conflict")
        self.assertEqual(len(self.pids()), 1)

    def test_no_key_unchanged_behavior(self):
        self.assertEqual(self.create().status_code, 200)
        self.assertEqual(self.create().status_code, 200)
        self.assertEqual(len(self.pids()), 2)  # 沒帶鍵 → 各建一個（原行為）

    def test_pending_conflict_has_retry_after(self):
        # 模擬「另一個請求搶佔後還在建立中」：以同一把鍵、同一份正規化內容先寫入 pending
        idea = "一個人走進暗黑森林，感受難以置信"
        sha = self.appmod._create_request_sha({"idea": idea, "duration": 24}, idea, 24.0)
        self.idem.claim("anonymous", self.appmod.IDEM_OP_CREATE, "k-pend", sha, {})
        r = self.create(key="k-pend")
        self.assertEqual(r.status_code, 409)
        body = r.get_json()
        self.assertEqual(body.get("code"), "idempotency_pending")
        self.assertIn("retry_after", body)
        self.assertEqual(len(self.pids()), 0)  # 未搶到 → 不建專案


class ExpectedUserMismatchTest(StartBase):
    """§4.3（dev 模式部分）：X-Expected-User 與目前使用者不符 → 409、不建立（D23）。"""

    def test_expected_user_mismatch_409(self):
        r = self.client.post("/api/projects", json={"idea": "x"},
                             headers={**H, "Idempotency-Key": "k-uid", "X-Expected-User": "42"})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json().get("error"), "identity_changed")
        self.assertEqual(len(self.pids()), 0)


TEST_URL = os.environ.get("TEST_DATABASE_URL", "")


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class ResendAfterLoginTest(unittest.TestCase):
    """§4.3（真實 IAM 模式，需 TEST_DATABASE_URL）：匿名 401（gate 擋在 claim 之前）→
    登入後同一把鍵原地重送只建 1 個專案；X-Expected-User 不符 → 409。"""

    @classmethod
    def setUpClass(cls):
        cls._data = Path(tempfile.mkdtemp(prefix="reach-start01-iam-"))
        for sub in ("projects", "jobs", "media", "idempotency"):
            (cls._data / sub).mkdir()
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": TEST_URL, "APP_ENV": "production",
                                               "REACH_DATA_DIR": str(cls._data)})
        cls.env.start()
        from reach_video.iam import db
        from reach_video.iam import service as iam_service
        import app as appmod
        from reach_video import store
        from reach_video.services import idempotency as idem
        cls.db, cls.iam_service, cls.appmod, cls.store, cls.idem = db, iam_service, appmod, store, idem
        db.migrate()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        shutil.rmtree(cls._data, True)

    def setUp(self):
        with self.db.tx() as cur:
            cur.execute("TRUNCATE users, invitations, audit_logs RESTART IDENTITY CASCADE")
        self.tmp = Path(tempfile.mkdtemp(prefix="reach-start01-t-"))  # 每測試獨立檔案區（不跨測試殘留）
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.multiple(self.store, PROJECTS=self.tmp / "projects",
                                MEDIA=self.tmp / "media", JOBS=self.tmp / "jobs")
        p.start(); self.addCleanup(p.stop)
        i = mock.patch.object(self.idem, "IDEM_ROOT", self.tmp / "idempotency")
        i.start(); self.addCleanup(i.stop)
        self.iam_service.bootstrap_owner("Boss@Example.com", "correct-horse-battery")
        self.c = self.appmod.app.test_client()
        self.c.post("/api/auth/login", json={"email": "boss@example.com", "password": "correct-horse-battery"},
                    headers=H)

    def pids(self):
        return [p["id"] for p in self.store.list_projects()]

    def test_401_then_login_resend_same_key(self):
        key = "k-login-1"
        idea = "一個人走進暗黑森林，感受難以置信"
        anon = self.appmod.app.test_client()  # 未登入
        r401 = anon.post("/api/projects", json={"idea": idea}, headers={**H, "Idempotency-Key": key})
        self.assertEqual(r401.status_code, 401)
        self.assertEqual(len(self.pids()), 0)  # gate 擋在 claim 之前：未消耗鍵、未建專案
        # 登入成功後帶同一把鍵原地重送 → 只建 1 個
        r = self.c.post("/api/projects", json={"idea": idea}, headers={**H, "Idempotency-Key": key})
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(len(self.pids()), 1)
        # 同鍵＋X-Expected-User 帶本人 id → 仍回同一個 plan，不建第二個
        uid = self.c.get("/api/auth/me", headers=H).get_json()["user"]["id"]
        r2 = self.c.post("/api/projects", json={"idea": idea},
                         headers={**H, "Idempotency-Key": key, "X-Expected-User": str(uid)})
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.get_json()["plan"]["id"], r.get_json()["plan"]["id"])
        self.assertEqual(len(self.pids()), 1)

    def test_expected_user_mismatch_409_iam(self):
        uid = self.c.get("/api/auth/me", headers=H).get_json()["user"]["id"]
        r = self.c.post("/api/projects", json={"idea": "x"},
                        headers={**H, "Idempotency-Key": "k-uid-x", "X-Expected-User": str(int(uid) + 1)})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json().get("error"), "identity_changed")
        self.assertEqual(len(self.pids()), 0)


if __name__ == "__main__":
    unittest.main()
