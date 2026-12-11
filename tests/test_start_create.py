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
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}

IDEA = "一個人走進暗黑森林，感受難以置信"  # 各測試共用的建立範例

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


def _blocking_chat(event):
    """mock providers.chat 用：等 event 才回，讓 script job 停在 running。"""
    def handler(*a, **k):
        event.wait(5)
        return LLM_SCRIPT
    return handler


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class IamBase(unittest.TestCase):
    """IAM 模式基底（需 TEST_DATABASE_URL）：PG 帳號 + 每測試獨立檔案區。"""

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
        # app.py 自己 import 的 DATA/PROJECTS（gate 的 _project_ws、刪除路由用）也要指向同
        # 一個 per-test 區，否則 IAM 模式授權會讀到 class 層舊路徑而 404。
        a = mock.patch.multiple(self.appmod, DATA=self.tmp, PROJECTS=self.tmp / "projects")
        a.start(); self.addCleanup(a.stop)
        i = mock.patch.object(self.idem, "IDEM_ROOT", self.tmp / "idempotency")
        i.start(); self.addCleanup(i.stop)
        self.iam_service.bootstrap_owner("Boss@Example.com", "correct-horse-battery")
        self.c = self.appmod.app.test_client()
        self.c.post("/api/auth/login", json={"email": "boss@example.com", "password": "correct-horse-battery"},
                    headers=H)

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
        self.fail(f"job {jid} 未收斂：{job}")


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class ResendAfterLoginTest(IamBase):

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


class AutoScriptCreateTest(StartBase):
    """§4.4：auto_script=true → 回 {plan, job}；成功後專案有分鏡（AI 改暫定片名）；
    失敗（ProviderError／401 Key／逾時）→ job error、專案保留、script_error 中文原因。"""

    def test_auto_script_success(self):
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_SCRIPT):
            r = self.create(key="k-auto-1", auto_script=True)
            self.assertEqual(r.status_code, 200, r.get_json())
            body = r.get_json()
            self.assertIn("job", body)
            self.assertEqual(body["job"]["kind"], "script")
            job = self.wait_job(body["job"]["id"])  # worker 也在 mock 視窗內跑完
        self.assertEqual(job["state"], "succeeded")
        plan = self.store.load_project(body["plan"]["id"])
        self.assertEqual(len(plan["shots"]), 2)  # 有分鏡
        self.assertEqual(plan["stage"], "storyboard")
        self.assertEqual(plan["title"], "夜市微光")  # title_auto → 劇本展開時 AI 改名
        self.assertEqual(plan["title_source"], "cut")  # 使用者沒自訂 → AI 名只取代暫定

    def test_auto_script_provider_error_keeps_project(self):
        with mock.patch.object(self.appmod.providers, "chat",
                               side_effect=self.appmod.ProviderError("aliyun", "[aliyun] 連線失敗：ReadTimeout")):
            r = self.create(key="k-auto-2", auto_script=True)
            self.assertEqual(r.status_code, 200)  # 建立本身成功
            body = r.get_json()
            job = self.wait_job(body["job"]["id"])
        self.assertEqual(job["state"], "error")
        self.assertIn("逾時", job["message"])
        pid = body["plan"]["id"]
        plan = self.store.load_project(pid)  # 專案保留
        self.assertEqual(plan["stage"], "character")  # 沒有分鏡（未展開）
        err = plan["script_error"]
        self.assertIn("逾時", err["message"])
        self.assertTrue(err["at"])
        self.assertEqual(err["provider"], "aliyun")

    def test_auto_script_401_key(self):
        with mock.patch.object(self.appmod.providers, "chat",
                               side_effect=self.appmod.ProviderError("aliyun", "401 Unauthorized")):
            r = self.create(key="k-auto-3", auto_script=True)
            job = self.wait_job(r.get_json()["job"]["id"])
        self.assertEqual(job["state"], "error")
        self.assertIn("401", job["message"])  # explain_failure 轉換後仍保留原文（R2/S5 金鑰無效規則）

    def test_idempotent_replay_returns_same_job(self):
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_SCRIPT):
            r1 = self.create(key="k-auto-4", auto_script=True)
            r2 = self.create(key="k-auto-4", auto_script=True)  # 冪等重送
            job = self.wait_job(r1.get_json()["job"]["id"])
        self.assertEqual(r1.get_json()["plan"]["id"], r2.get_json()["plan"]["id"])
        self.assertEqual(r1.get_json()["job"]["id"], r2.get_json()["job"]["id"])  # 不排第二個
        self.assertEqual(len(self.pids()), 1)
        self.assertEqual(job["state"], "succeeded")


class ScriptJobEndpointTest(StartBase):
    """§4.5：P1-3 排入／進行中再排 409；重試沿用原專案。"""

    def _block_chat(self, event):
        def handler(*a, **k):
            event.wait(5)  # 模擬 LLM 執行中
            return LLM_SCRIPT
        return handler

    def test_busy_conflict_then_retry_same_project(self):
        pid = self.create().get_json()["plan"]["id"]
        release = threading.Event()
        with mock.patch.object(self.appmod.providers, "chat", side_effect=self._block_chat(release)):
            r1 = self.client.post(f"/api/projects/{pid}/script/jobs", json={}, headers=H)
            self.assertEqual(r1.status_code, 200, r1.get_json())
            jid1 = r1.get_json()["job"]["id"]
            r2 = self.client.post(f"/api/projects/{pid}/script/jobs", json={}, headers=H)
            self.assertEqual(r2.status_code, 409)
            self.assertEqual(r2.get_json().get("code"), "script_busy")
            self.assertEqual(r2.get_json()["job"]["id"], jid1)  # 附既有 job
            release.set()
            self.wait_job(jid1)
        n_before = len(self.pids())
        r3 = self.client.post(f"/api/projects/{pid}/script/jobs", json={}, headers=H)  # 失敗後重試
        if r3.status_code == 200:  # 前一次成功 → 專案已有分鏡仍可重排（新 job）
            self.assertEqual(len(self.pids()), n_before)  # 沿用原專案，不新增
            self.wait_job(r3.get_json()["job"]["id"])
        else:
            self.assertEqual(r3.status_code, 409)

    def test_unapproved_cast_job_error(self):
        pid = self.create().get_json()["plan"]["id"]
        plan = self.store.load_project(pid)
        plan["cast"] = [{"id": "C1", "name": "x", "description": "y", "status": "draft"}]
        self.store.save_project(plan)
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_SCRIPT):
            r = self.client.post(f"/api/projects/{pid}/script/jobs", json={}, headers=H)
            self.assertEqual(r.status_code, 200)  # 排入成功
            job = self.wait_job(r.get_json()["job"]["id"])
        self.assertEqual(job["state"], "error")
        self.assertIn("尚未確認", job["message"])  # 業務驗證錯誤也寫成中文原因
        self.assertIn("尚未確認", self.store.load_project(pid)["script_error"]["message"])


class LifecycleTest(StartBase):
    """§4.8：/api/projects 每筆專案附 lifecycle（唯讀推導）；五種狀態各一案例＋最新 job 優先。"""

    def _job(self, pid, state, n=1):
        for i in range(n):
            self.store.save_job({"id": uuid.uuid4().hex[:12], "kind": "script", "project_id": pid,
                                 "state": state, "created_at": "2026-12-10 12:00:00",
                                 "updated_at": "2026-12-10 12:00:00"})

    def _life(self):
        r = self.client.get("/api/projects", headers=H)
        self.assertEqual(r.status_code, 200)
        return {p["id"]: p.get("lifecycle") for p in r.get_json()["projects"]}

    def test_preparing_queued(self):
        pid = self.create(key="k-lc-1").get_json()["plan"]["id"]
        self._job(pid, "queued")
        self.assertEqual(self._life()[pid], "preparing")

    def test_scripting_running(self):
        pid = self.create(key="k-lc-2").get_json()["plan"]["id"]
        self._job(pid, "running")
        self.assertEqual(self._life()[pid], "scripting")

    def test_failed_error_without_expanded_script(self):
        pid = self.create(key="k-lc-3").get_json()["plan"]["id"]
        plan = self.store.load_project(pid)
        self._job(pid, "error")
        self.assertIsNone(plan["script"])  # 沒有展開出的分鏡（模板鏡不算）
        self.assertEqual(self._life()[pid], "failed")

    def test_done_with_film(self):
        pid = self.create(key="k-lc-4").get_json()["plan"]["id"]
        plan = self.store.load_project(pid)
        plan["script"] = {}
        plan["film"] = {"file": "a.mp4"}
        self.store.save_project(plan)
        self.assertEqual(self._life()[pid], "done")

    def test_awaiting_without_job(self):
        pid = self.create(key="k-lc-5").get_json()["plan"]["id"]
        self.assertEqual(self._life()[pid], "awaiting")  # 無 job、無展開分鏡

    def test_succeeded_without_film_is_awaiting(self):
        pid = self.create(key="k-lc-6").get_json()["plan"]["id"]
        plan = self.store.load_project(pid)
        plan["script"] = {}
        self.store.save_project(plan)
        self._job(pid, "succeeded")
        self.assertEqual(self._life()[pid], "awaiting")  # 展開成功但還沒合成影片

    def test_latest_job_wins(self):
        pid = self.create(key="k-lc-7").get_json()["plan"]["id"]
        plan = self.store.load_project(pid)
        plan["script"] = None
        self.store.save_project(plan)
        self._job(pid, "error")
        self.assertEqual(self._life()[pid], "failed")
        self._job(pid, "queued")  # 失敗後重新排入（較新的 job）
        self.assertEqual(self._life()[pid], "preparing")


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class LifecycleIamTest(IamBase):
    """§4.7（IAM 模式）：匿名 /api/projects——public 專案附 lifecycle 但不含 job 內容；
    帳號 B 讀不到帳號 A 的 script job（404）。"""

    def test_anonymous_list_has_lifecycle_but_no_jobs(self):
        r = self.c.post("/api/projects", json={"idea": IDEA, "title": "匿名生命週期"},
                        headers={**H, "Idempotency-Key": "k-lc-anon-1"})
        self.assertEqual(r.status_code, 200)
        pid = r.get_json()["plan"]["id"]
        release = threading.Event()
        self.addCleanup(release.set)
        with mock.patch.object(self.appmod.providers, "chat", side_effect=_blocking_chat(release)):
            rj = self.c.post(f"/api/projects/{pid}/script/jobs", json={}, headers=H)
            self.assertEqual(rj.status_code, 200, rj.get_json())
            jid = rj.get_json()["job"]["id"]
            rv = self.c.put(f"/api/projects/{pid}/visibility", json={"visibility": "public"}, headers=H)
            self.assertEqual(rv.status_code, 200, rv.get_json())
            # 匿名（無 session cookie）列表：有 lifecycle、jobs=[]、專案物件不含 job
            anon = self.appmod.app.test_client()
            rl = anon.get("/api/projects", headers=H)
            self.assertEqual(rl.status_code, 200)
            data = rl.get_json()
            mine = [p for p in data["projects"] if p["id"] == pid]
            self.assertTrue(mine)
            # worker 可能在 GET 前已把 queued 推進成 running——lifecycle 必須如實映射當下狀態
            live = self.store.load_job(jid)["state"]
            expected = {"queued": "preparing", "running": "scripting"}[live]
            self.assertEqual(mine[0]["lifecycle"], expected)
            self.assertEqual(data["jobs"], [])
            self.assertNotIn("job", mine[0])
            # 帳號 B（非成員）讀 A 的 script job → 404
            with self.db.tx() as cur:
                self.iam_service._create_user(cur, "b@example.com", "b-password-123", "member", "B")
            c2 = self.appmod.app.test_client()
            c2.post("/api/auth/login", json={"email": "b@example.com", "password": "b-password-123"}, headers=H)
            r404 = c2.get(f"/api/jobs/{jid}", headers=H)
            self.assertEqual(r404.status_code, 404)
            release.set()
            self.wait_job(jid)  # worker 在 mock 視窗內收尾


class ScriptJobRecoverTest(StartBase):
    """§4.6：重啟回收——queued/running script job 重排一次（attempts 上限 1）；超過 → error。"""

    def _mk_script_job(self, pid, state, attempts):
        job = {"id": "eeeeeeeeeee1", "kind": "script", "project_id": pid, "state": state,
               "message": "", "attempts": attempts,
               "created_at": "2026-12-10 18:00:00", "updated_at": "2026-12-10 18:00:00"}
        self.store.save_job(job)
        return job

    def test_queued_job_rescheduled_once(self):
        pid = self.create().get_json()["plan"]["id"]
        self._mk_script_job(pid, "queued", 0)
        n = self.appmod.recover_orphan_local_jobs()
        self.assertEqual(n, 1)
        job = self.store.load_job("eeeeeeeeeee1")
        self.assertEqual((job["state"], job["attempts"]), ("queued", 1))  # 重排一次
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_SCRIPT):
            job = self.wait_job("eeeeeeeeeee1")
        self.assertEqual(job["state"], "succeeded")  # 重排後真的會跑完

    def test_second_restart_marks_error(self):
        pid = self.create().get_json()["plan"]["id"]
        self._mk_script_job(pid, "running", 1)  # 已重排過一次又中斷
        self.appmod.recover_orphan_local_jobs()
        job = self.store.load_job("eeeeeeeeeee1")
        self.assertEqual((job["state"], job["message"]), ("error", "伺服器重啟中斷"))

    def test_cancelling_script_job_finalized(self):
        pid = self.create().get_json()["plan"]["id"]
        self._mk_script_job(pid, "cancelling", 0)
        self.appmod.recover_orphan_local_jobs()
        self.assertEqual(self.store.load_job("eeeeeeeeeee1")["state"], "cancelled")

    def test_local_video_job_still_error_marked(self):
        pid, sid = self.create().get_json()["plan"]["id"], None
        sid = self.store.load_project(pid)["shots"][0]["id"]
        self.store.save_job({"id": "fffffffffff1", "kind": "video", "project_id": pid, "shot_id": sid,
                             "provider": "local-wan", "task_id": "local-abc", "state": "running",
                             "created_at": "2026-12-10 18:00:00"})
        n = self.appmod.recover_orphan_local_jobs()
        self.assertEqual(n, 1)
        self.assertEqual(self.store.load_job("fffffffffff1")["message"], self.appmod.ORPHAN_LOCAL_JOB_MESSAGE)


class ScriptJobIsolationTest(StartBase):
    """§4.7（單元層）：非工作區成員讀 script job → 404（沿用 803c97a 讀取隔離）。"""

    def test_non_member_gets_404(self):
        pid = self.create().get_json()["plan"]["id"]
        release = threading.Event()
        with mock.patch.object(self.appmod.providers, "chat", side_effect=self._block(release)):
            r = self.client.post(f"/api/projects/{pid}/script/jobs", json={}, headers=H)
            jid = r.get_json()["job"]["id"]
            ws = self.appmod.ws
            with self.appmod.app.test_request_context(f"/api/jobs/{jid}"), \
                    mock.patch.object(self.appmod.iam_http, "_dev_anonymous", return_value=False), \
                    mock.patch.object(self.appmod, "_project_ws", return_value="w_other"), \
                    mock.patch.object(ws, "authorize", side_effect=ws.AuthzError(403, "forbidden")):
                with self.assertRaises(ws.AuthzError) as cm:
                    self.appmod.api_job_status(jid)
            self.assertEqual(cm.exception.args[0] if cm.exception.args else None, ws.not_found().args[0])
            release.set()
            self.wait_job(jid)

    def _block(self, event):
        def handler(*a, **k):
            event.wait(5)
            return LLM_SCRIPT
        return handler


class IdemKeyReleaseTest(StartBase):
    """F1（R1）：claim 之前的出口不消耗鍵——同鍵重送不得卡 409 idempotency_pending。
    三個原本在 claim 之後的出口各一案例（authorize 403/404、workspace_id 無效 400、
    個人工作區尚未建立 409）。"""

    def _no_idem_record(self, key):
        path = self.idem._path("anonymous", self.appmod.IDEM_OP_CREATE, key)
        self.assertFalse(path.is_file(), f"鍵 {key} 不應被 claim（不應留下紀錄）")

    def test_workspace_invalid_400_does_not_consume_key(self):
        with mock.patch.object(self.appmod, "_visible_wids", return_value=["w_1234567890"]):
            r1 = self.create(key="k-f1-400", workspace_id="bogus")
            self.assertEqual(r1.status_code, 400)
            self._no_idem_record("k-f1-400")  # 同鍵原樣重送 → 同樣 400，不是 pending
            r2 = self.create(key="k-f1-400", workspace_id="bogus")
            self.assertEqual(r2.status_code, 400)
            self.assertNotEqual(r2.get_json().get("code"), "idempotency_pending")
        r3 = self.create(key="k-f1-400")  # 之後改用合法內容＋同一把鍵（前端換鍵前的兜底）
        self.assertEqual(r3.status_code, 200)
        self.assertEqual(len(self.pids()), 1)

    def test_authorize_fail_does_not_consume_key(self):
        with mock.patch.object(self.appmod, "_visible_wids", return_value=["w_1234567890"]), \
             mock.patch.object(self.appmod.ws, "authorize",
                               side_effect=self.appmod.ws.AuthzError(403, "forbidden")):
            r1 = self.create(key="k-f1-403", workspace_id="w_1234567890")
            self.assertEqual(r1.status_code, 403)
            self._no_idem_record("k-f1-403")
            r2 = self.create(key="k-f1-403", workspace_id="w_1234567890")  # 同鍵重送 → 同樣 403
            self.assertEqual(r2.status_code, 403)
            self.assertNotEqual(r2.get_json().get("code"), "idempotency_pending")
        self.assertEqual(len(self.pids()), 0)

    def test_personal_workspace_missing_409_does_not_consume_key(self):
        with mock.patch.object(self.appmod, "_visible_wids", return_value=["w_1234567890"]), \
             mock.patch.object(self.appmod, "_personal_wid", return_value=None):
            r1 = self.create(key="k-f1-409")
            self.assertEqual(r1.status_code, 409)
            self.assertEqual(r1.get_json().get("error"), "個人工作區尚未建立")
            self._no_idem_record("k-f1-409")
            r2 = self.create(key="k-f1-409")  # 同鍵重送 → 同樣 409，不是 pending
            self.assertEqual(r2.status_code, 409)
            self.assertNotEqual(r2.get_json().get("code"), "idempotency_pending")
        self.assertEqual(len(self.pids()), 0)

    def test_save_failure_releases_key_via_fail(self):
        """claim 之後 save_project 例外 → fail() 釋放鍵；同鍵重送可正常建立。"""
        with mock.patch.object(self.appmod, "save_project", side_effect=RuntimeError("disk full")):
            r1 = self.create(key="k-f1-fail")
            self.assertEqual(r1.status_code, 500)
        path = self.idem._path("anonymous", self.appmod.IDEM_OP_CREATE, "k-f1-fail")
        self.assertEqual(json.loads(path.read_text())["state"], "failed")  # 已釋放
        r2 = self.create(key="k-f1-fail")  # TAKEOVER 重做 → 成功
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(len(self.pids()), 1)


class IdemCrashRecoveryTest(StartBase):
    """F1（R1）：claim 後程序消失（pending 殘留）→ 逾時接手；reserved pid 已落盤不重建、
    未落盤沿用同一 pid 重做，都只有 1 個專案。"""

    def _pending_record(self, key, pid, age_s):
        """模擬 kill -9：claim 之後、complete 之前程序消失——直接寫 pending 紀錄。"""
        body = {"idea": IDEA}
        sha = self.appmod._create_request_sha(body, IDEA, 24.0)
        rec = {"principal": "anonymous", "operation": self.appmod.IDEM_OP_CREATE,
               "idempotency_key": key, "request_sha256": sha, "state": "pending",
               "reserved_ids": {"pid": pid}, "result_ref": None,
               "expires_at": time.time() + 86400,
               "updated_at": (datetime.now(timezone.utc) - timedelta(seconds=age_s)).isoformat(timespec="seconds")}
        path = self.idem._path("anonymous", self.appmod.IDEM_OP_CREATE, key)
        path.parent.mkdir(parents=True, exist_ok=True)  # claim 才會建目錄；直接寫入前先補
        self.idem._atomic_write(path, rec)
        return body

    def _send(self, key, body):
        return self.client.post("/api/projects", json=body, headers={**H, "Idempotency-Key": key})

    def test_takeover_pid_absent_recreates_with_same_pid(self):
        pid = "a1b2c3d4e5"  # 預留但沒落盤（crash 在 save_project 之前）
        body = self._pending_record("k-crash-1", pid, age_s=61)
        with mock.patch.dict(os.environ, {"REACH_IDEM_CREATE_PENDING_SECONDS": "60"}):
            r = self._send("k-crash-1", body)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(r.get_json()["plan"]["id"], pid)  # 沿用預留 pid，不產生第二個 id
        self.assertEqual(len(self.pids()), 1)

    def test_takeover_pid_exists_returns_existing(self):
        # crash 在 save_project 之後、complete 之前：專案已落盤
        plan = self.appmod.pipeline.make_plan(title="x", idea=IDEA, style="s", duration=24, ratio="16:9",
                                              character="", location="")
        self.store.save_project(plan, create=True)
        body = self._pending_record("k-crash-2", plan["id"], age_s=61)
        with mock.patch.dict(os.environ, {"REACH_IDEM_CREATE_PENDING_SECONDS": "60"}):
            r = self._send("k-crash-2", body)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(r.get_json()["plan"]["id"], plan["id"])  # 回既有專案
        self.assertEqual(len(self.pids()), 1)  # 不重建第二個
        # 鍵已完成：再一次同鍵重送走 DONE、回同一個 plan
        r2 = self._send("k-crash-2", body)
        self.assertEqual(r2.get_json()["plan"]["id"], plan["id"])
        self.assertEqual(len(self.pids()), 1)

    def test_fresh_pending_still_409_in_progress(self):
        """預設（未設 env）或時限未到：同鍵並發仍是 409 pending（不誤接手）。"""
        pid = "b1b2c3d4e5"
        body = self._pending_record("k-crash-3", pid, age_s=1)
        r = self._send("k-crash-3", body)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json().get("code"), "idempotency_pending")
        self.assertEqual(len(self.pids()), 0)


class SyncExpandBusyTest(StartBase):
    """S1（R1）：同步 /script/expand 在有進行中 script job 時回 409 script_busy。"""

    def test_sync_expand_busy_409(self):
        pid = self.create(key="k-s1-1").get_json()["plan"]["id"]  # 不帶 auto_script，避免建立本身的 job 干擾
        release = threading.Event()
        self.addCleanup(release.set)
        with mock.patch.object(self.appmod.providers, "chat", side_effect=_blocking_chat(release)):
            rj = self.client.post(f"/api/projects/{pid}/script/jobs", json={}, headers=H)
            self.assertEqual(rj.status_code, 200, rj.get_json())
            jid = rj.get_json()["job"]["id"]
            rs = self.client.post(f"/api/projects/{pid}/script/expand", json={}, headers=H)
            self.assertEqual(rs.status_code, 409)
            self.assertEqual(rs.get_json().get("code"), "script_busy")
            self.assertEqual(rs.get_json().get("job", {}).get("id"), jid)
            release.set()
            self.wait_job(jid)

    def test_sync_expand_ok_when_no_active_job(self):
        pid = self.create(key="k-s1-2").get_json()["plan"]["id"]
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_SCRIPT):
            rs = self.client.post(f"/api/projects/{pid}/script/expand", json={}, headers=H)
        self.assertEqual(rs.status_code, 200)  # 無進行中 job → 行為不變


class LatestScriptJobScanTest(StartBase):
    """S2（R1）：script job 超過舊 limit=30 之後，較舊專案的 failed 仍要算得出來。"""

    def test_failed_beyond_30_jobs_still_failed(self):
        pid = self.create(key="k-s2-1").get_json()["plan"]["id"]
        plan = self.store.load_project(pid)
        plan["script"] = None
        self.store.save_project(plan)
        self.store.save_job({"id": uuid.uuid4().hex[:12], "kind": "script", "project_id": pid,
                             "state": "error", "message": "x", "attempts": 1,
                             "created_at": "2026-12-10 12:00:00", "updated_at": "2026-12-10 12:00:00"})
        # 補 35 筆其他專案的較新 script job（舊 limit=30 會把上面的 error 擠掉）
        for i in range(35):
            self.store.save_job({"id": uuid.uuid4().hex[:12], "kind": "script", "project_id": f"ffffffffff{i:02d}"[:10],
                                 "state": "succeeded", "message": "", "attempts": 1,
                                 "created_at": "2026-12-10 12:01:00", "updated_at": "2026-12-10 12:01:00"})
            time.sleep(0.005)  # 確保 mtime 遞增（新→舊排序穩定）
        r = self.client.get("/api/projects", headers=H)
        mine = [p for p in r.get_json()["projects"] if p["id"] == pid]
        self.assertEqual(mine[0]["lifecycle"], "failed")  # 不會被 30 筆上限擠成 awaiting


if __name__ == "__main__":
    unittest.main()
