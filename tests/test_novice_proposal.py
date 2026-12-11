"""NOVICE-01：首頁新手區／專業區＋AI 創作提案（一句話 → 可繼續創作的故事專案）。

全部 Mock Provider（providers.chat 以 mock 取代），不連網、不計費、不寫正式 data/：
store 的 PROJECTS／JOBS／MEDIA 與 idempotency.IDEM_ROOT 一律 patch 到暫存目錄
（比照 tests/test_start_create.py 手法）。

涵蓋：
- 建立端點 auto_proposal／duration="auto"／style="auto"（智慧欄位記號、暫定 30 秒）
- proposal job：背景完成寫回 plan["proposal"]、進行中 409、失敗中文原因、重啟回收（recover）
- adopt：title（未自訂時）／style／duration 套用；character_drafts 只是草稿（不生圖、不確認）；
  stage=character/script（不需要主角 → script，不被角色關卡擋）
- PATCH proposal：白名單欄位修改、驗證
- 劇本 prompt 含提案內容（logline／synopsis／tone）
- 權限：非成員 404、viewer 403（_ws_reverify 授權比照既有寫入路由）
- 舊專案（無 proposal）行為不變
"""
import base64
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

IDEA = "一隻狗狗跑到公園裡，尋找一個每天陪牠玩耍的小朋友。"

LLM_PROPOSAL = json.dumps({
    "title": "等你回來的那一天",
    "tone": "溫馨治癒",
    "style": "動畫",
    "duration_seconds": 45,
    "logline": "一隻柴犬每天跑到公園，尋找曾經每天陪牠玩耍的小朋友，相信總有一天會再一起奔跑。",
    "synopsis": ["狗狗每天到公園的長椅邊等待", "牠回憶起與小朋友玩耍的午後",
                 "某天公園裡出現熟悉的身影", "他們再次一起奔跑在草地上"],
    "needs_protagonist": True,
    "characters": [{"name": "小黃", "role": "主角",
                    "description": "米黃色柴犬，戴紅色項圈，耳朵下垂，個性活潑親人"}],
}, ensure_ascii=False)

LLM_PROPOSAL_THEME = json.dumps({
    "title": "城市醒來之前", "tone": "安靜紀錄", "style": "紀錄片", "duration_seconds": 30,
    "logline": "清晨四點的城市，從空蕩的街道到第一班公車，記錄這座城市醒來之前的五分鐘。",
    "synopsis": ["凌晨的街道只有路燈", "垃圾車與第一間早餐店", "第一班公車駛進站牌", "天光亮起，城市醒來"],
    "needs_protagonist": False, "characters": [],
}, ensure_ascii=False)

LLM_SCRIPT = json.dumps({
    "elements": ["公園", "長椅"], "beats": [{"beat": "建立", "description": "黃昏的公園"}],
    "shots": [{"beat": "建立", "framing": "wide", "camera": "drone", "action": "a", "lighting": "warm",
               "positive_prompt": "park at dusk", "character_ids": []},
              {"beat": "結局", "framing": "close", "camera": "locked", "action": "b", "lighting": "warm",
               "positive_prompt": "dog running", "character_ids": []}],
    "narration": "公園的黃昏。", "title": "等你回來的那一天",
}, ensure_ascii=False)


class NoviceBase(unittest.TestCase):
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
        payload = {"idea": body.pop("idea", IDEA), **body}
        return self.client.post("/api/projects", json=payload, headers=headers)

    def wait_job(self, jid, states=("succeeded", "error", "failed"), timeout=10.0):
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

    def plan(self, pid):
        return self.store.load_project(pid)

    def _new(self, **kw):
        r = self.create(key=f"k-{time.time_ns()}", **kw)
        self.assertEqual(r.status_code, 200)
        return r.get_json()["plan"]["id"]

    def _prepared(self):
        """建立專案並完成一份提案（LLM mock）。"""
        r = self.create(key=f"k-{time.time_ns()}", duration="auto", style="auto")
        pid = r.get_json()["plan"]["id"]
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_PROPOSAL):
            jid = self.client.post(f"/api/projects/{pid}/proposal/jobs", headers=H).get_json()["job"]["id"]
            self.wait_job(jid)
        return pid


class CreateAutoProposalTest(NoviceBase):
    """建立端點：auto_proposal／智慧欄位記號。"""

    def test_auto_proposal_enqueues_proposal_job(self):
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_PROPOSAL):
            r = self.create(key="k-nov-1", auto_proposal=True, duration="auto", style="auto", ratio="9:16")
            self.assertEqual(r.status_code, 200)
            body = r.get_json()
            self.assertEqual(self.wait_job(body["job"]["id"]).get("state"), "succeeded")
        self.assertEqual(body["job"]["kind"], "proposal")
        plan = body["plan"]
        self.assertTrue(plan["duration_auto"])   # 智慧片長：暫定 30 秒、提案完成後取代
        self.assertTrue(plan["style_auto"])      # 智慧風格：採用時寫入
        self.assertEqual(float(plan["duration_seconds"]), 30.0)
        self.assertEqual(plan["ratio"], "9:16")
        self.assertEqual(plan["style"], "智慧")

    def test_auto_script_branch_kept(self):
        """既有 auto_script 分支不變（job kind=script）。"""
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_SCRIPT):
            r = self.create(key="k-nov-2", auto_script=True)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.get_json()["job"]["kind"], "script")
            self.assertEqual(self.wait_job(r.get_json()["job"]["id"]).get("state"), "succeeded")

    def test_duration_validation(self):
        r = self.create(duration="abc")
        self.assertEqual(r.status_code, 400)


class ProposalJobTest(NoviceBase):
    """proposal job：完成寫回、409、失敗原因、重新整理後仍可見。"""

    def test_status_endpoint_returns_proposal_job(self):
        """/api/jobs/<id> 對 proposal job 不得走 video_poll（修前 KeyError → 500）。"""
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_PROPOSAL):
            r = self.create(key="k-status-1", auto_proposal=True)
            self.assertEqual(r.status_code, 200)
            jid = r.get_json()["job"]["id"]
            self.assertEqual(self.wait_job(jid).get("state"), "succeeded")
        st = self.client.get(f"/api/jobs/{jid}", headers=H)
        self.assertEqual(st.status_code, 200)
        self.assertEqual(st.get_json()["job"]["state"], "succeeded")
        self.assertEqual(st.get_json()["job"]["kind"], "proposal")

    def test_completes_and_writes_proposal(self):
        pid = self._new(style="auto", duration="auto")  # 智慧風格＋智慧片長 → 提案決定
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_PROPOSAL):
            r = self.client.post(f"/api/projects/{pid}/proposal/jobs", headers=H)
            self.assertEqual(r.status_code, 200)
            job = self.wait_job(r.get_json()["job"]["id"])
        self.assertEqual(job["state"], "succeeded")
        plan = self.plan(pid)
        prop = plan["proposal"]
        self.assertEqual(prop["title"], "等你回來的那一天")
        self.assertEqual(prop["tone"], "溫馨治癒")
        self.assertEqual(prop["style"], "動畫")           # 智慧 → 提案風格
        self.assertEqual(prop["duration_seconds"], 45)
        self.assertEqual(len(prop["synopsis"]), 4)         # 起承轉合
        self.assertTrue(prop["needs_protagonist"])
        self.assertEqual(prop["characters"][0]["name"], "小黃")
        self.assertIn("provider", prop); self.assertIn("model", prop); self.assertIn("created_at", prop)
        self.assertEqual(float(plan["duration_seconds"]), 45.0)  # 智慧片長：提案值取代暫定 30
        self.assertNotIn("proposal_error", plan)

    def test_user_specified_not_overridden(self):
        """使用者指定片長／風格 → 提案沿用、plan 不被覆蓋。"""
        pid = self._new(duration=15, style="紀錄片")
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_PROPOSAL):
            r = self.client.post(f"/api/projects/{pid}/proposal/jobs", headers=H)
            job = self.wait_job(r.get_json()["job"]["id"])
        self.assertEqual(job["state"], "succeeded")
        plan = self.plan(pid)
        self.assertEqual(float(plan["duration_seconds"]), 15.0)   # 使用者指定不被覆蓋
        self.assertEqual(plan["style"], "紀錄片")
        self.assertEqual(plan["proposal"]["duration_seconds"], 15)  # LLM 說 45，仍以使用者為準
        self.assertEqual(plan["proposal"]["style"], "紀錄片")

    def test_busy_409_with_existing_job(self):
        """進行中再排入 → 409 + 既有 job（code=proposal_busy）。"""
        pid = self._new()
        release = threading.Event()
        gate = {"first": True}

        def block_chat(provider, model, messages, **kw):
            if gate["first"]:
                gate["first"] = False
                release.wait(timeout=5)
            return LLM_PROPOSAL

        with mock.patch.object(self.appmod.providers, "chat", side_effect=block_chat):
            r1 = self.client.post(f"/api/projects/{pid}/proposal/jobs", headers=H)
            self.assertEqual(r1.status_code, 200)
            j1 = r1.get_json()["job"]
            deadline = time.time() + 5
            while time.time() < deadline and self.store.load_job(j1["id"]).get("state") != "running":
                time.sleep(0.02)
            r2 = self.client.post(f"/api/projects/{pid}/proposal/jobs", headers=H)
            release.set()
        self.assertEqual(r2.status_code, 409)
        self.assertEqual(r2.get_json()["code"], "proposal_busy")
        self.assertEqual(r2.get_json()["job"]["id"], j1["id"])
        self.assertEqual(self.wait_job(j1["id"]).get("state"), "succeeded")

    def test_failure_reason_in_chinese(self):
        """內容審核／金鑰類失敗 → job 與 plan["proposal_error"] 都是中文原因。"""
        pid = self._new()
        with mock.patch.object(self.appmod.providers, "chat",
                               side_effect=RuntimeError("401 Unauthorized")):
            r = self.client.post(f"/api/projects/{pid}/proposal/jobs", headers=H)
            job = self.wait_job(r.get_json()["job"]["id"])
        self.assertEqual(job["state"], "error")
        self.assertIn("API Key 無效", job["message"])
        plan = self.plan(pid)
        self.assertIn("API Key 無效", plan["proposal_error"]["message"])
        self.assertNotIn("proposal", plan)  # 失敗不留下半套提案

    def test_active_job_visible_after_refresh(self):
        """無瀏覽器輪詢下 job 仍會完成；進行中重新整理（GET 專案）→ active_proposal_job 可見。"""
        pid = self._new()
        release = threading.Event()
        gate = {"first": True}

        def block_chat(provider, model, messages, **kw):
            if gate["first"]:
                gate["first"] = False
                release.wait(timeout=5)
            return LLM_PROPOSAL

        with mock.patch.object(self.appmod.providers, "chat", side_effect=block_chat):
            r = self.client.post(f"/api/projects/{pid}/proposal/jobs", headers=H)
            jid = r.get_json()["job"]["id"]
            deadline = time.time() + 5
            while time.time() < deadline and self.store.load_job(jid).get("state") != "running":
                time.sleep(0.02)  # 等 worker 進到 mock 的 chat（避免 mock 先拆除的 race）
            g = self.client.get(f"/api/projects/{pid}", headers=H)
            active = g.get_json().get("active_proposal_job")
            release.set()
        self.assertIsNotNone(active)
        self.assertEqual(active["id"], jid)
        self.assertEqual(self.wait_job(jid).get("state"), "succeeded")
        self.assertIsNotNone(self.plan(pid).get("proposal"))  # 無輪詢也寫回

    def test_recover_orphan_proposal_job(self):
        """重啟回收：queued proposal job 重排一次並完成（與 script job 同規則）。"""
        pid = self._new(duration="auto")  # 智慧片長記號在 plan；不排 auto_proposal worker
        job = {"id": "bbbbbbbbbbb1", "kind": "proposal", "project_id": pid, "state": "running",
               "attempts": 0, "created_at": "2026-12-11 08:00:00", "updated_at": "2026-12-11 08:00:00"}
        self.store.save_job(job)
        n = self.appmod.recover_orphan_local_jobs()
        self.assertEqual(n, 1)
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_PROPOSAL):
            j = self.wait_job("bbbbbbbbbbb1")
        self.assertEqual(j["state"], "succeeded")
        self.assertIsNotNone(self.plan(pid).get("proposal"))
        self.assertEqual(float(self.plan(pid)["duration_seconds"]), 45.0)  # 智慧片長：重排後完成同樣取代


class AdoptProposalTest(NoviceBase):
    def _prepared(self, payload=LLM_PROPOSAL, **kw):
        r = self.create(key=f"k-{time.time_ns()}", duration="auto", style="auto", **kw)
        pid = r.get_json()["plan"]["id"]
        with mock.patch.object(self.appmod.providers, "chat", return_value=payload):
            jid = self.client.post(f"/api/projects/{pid}/proposal/jobs", headers=H).get_json()["job"]["id"]
            self.wait_job(jid)
        return pid

    def test_adopt_applies_fields_and_drafts(self):
        pid = self._prepared()
        r = self.client.post(f"/api/projects/{pid}/proposal/adopt", headers=H)
        self.assertEqual(r.status_code, 200)
        plan = r.get_json()["plan"]
        self.assertEqual(plan["title"], "等你回來的那一天")   # 未自訂片名 → 套用提案片名
        self.assertFalse(plan["title_auto"])
        self.assertEqual(plan["title_source"], "proposal")
        self.assertEqual(plan["style"], "動畫")               # 智慧風格 → 套用
        self.assertFalse(plan["style_auto"])
        self.assertEqual(float(plan["duration_seconds"]), 45.0)
        self.assertFalse(plan["duration_auto"])
        self.assertEqual(len(plan["character_drafts"]), 1)    # 只是草稿
        d = plan["character_drafts"][0]
        self.assertEqual(d["name"], "小黃")
        self.assertEqual(d["source"], "proposal")
        self.assertNotIn("sheet", d)                          # 沒有自動生圖
        self.assertEqual(plan["stage"], "character")
        self.assertTrue(plan["proposal_adopted"])
        self.assertEqual(plan["cast"], [])                    # 不自動建立 cast／不自動確認

    def test_adopt_no_protagonist_goes_script(self):
        """不需要主角 → stage=script，可直接生成劇本，不被角色關卡擋住。"""
        pid = self._prepared(payload=LLM_PROPOSAL_THEME)
        r = self.client.post(f"/api/projects/{pid}/proposal/adopt", headers=H)
        self.assertEqual(r.status_code, 200)
        plan = r.get_json()["plan"]
        self.assertEqual(plan["stage"], "script")
        self.assertEqual(plan["character_drafts"], [])
        # 直接生成劇本：主題短片模式（無 cast → 不擋）
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_SCRIPT) as mchat:
            r2 = self.client.post(f"/api/projects/{pid}/script/jobs", headers=H)
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(self.wait_job(r2.get_json()["job"]["id"]).get("state"), "succeeded")
        prompt = mchat.call_args[0][2][0]["content"]
        self.assertIn("主題短片模式", prompt)

    def test_adopt_keeps_user_title(self):
        """使用者自訂片名 → 採用不覆蓋 title。"""
        r = self.create(key=f"k-{time.time_ns()}", title="我的自訂片名", duration="auto", style="auto")
        pid = r.get_json()["plan"]["id"]
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_PROPOSAL):
            jid = self.client.post(f"/api/projects/{pid}/proposal/jobs", headers=H).get_json()["job"]["id"]
            self.wait_job(jid)
        plan = self.client.post(f"/api/projects/{pid}/proposal/adopt", headers=H).get_json()["plan"]
        self.assertEqual(plan["title"], "我的自訂片名")
        self.assertFalse(plan.get("title_auto"))  # 自訂片名本就無 title_auto；採用不得改 title

    def test_adopt_without_proposal_400(self):
        r = self.create(key=f"k-{time.time_ns()}")
        pid = r.get_json()["plan"]["id"]
        r2 = self.client.post(f"/api/projects/{pid}/proposal/adopt", headers=H)
        self.assertEqual(r2.status_code, 400)

    def test_adopt_clears_drafts_on_reproposer_readopt(self):
        """重新提案（換成不需要主角）→ 採用後 stage=script、草稿更新。"""
        pid = self._prepared()
        self.client.post(f"/api/projects/{pid}/proposal/adopt", headers=H)
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_PROPOSAL_THEME):
            jid = self.client.post(f"/api/projects/{pid}/proposal/jobs", headers=H).get_json()["job"]["id"]
            self.wait_job(jid)
        plan = self.client.post(f"/api/projects/{pid}/proposal/adopt", headers=H).get_json()["plan"]
        self.assertEqual(plan["character_drafts"], [])
        self.assertEqual(plan["stage"], "script")


class PatchProposalTest(NoviceBase):
    def test_patch_after_adopt_syncs_plan(self):
        """已採用後修改提案：片長／風格同步到製作；手改過的片名不被覆蓋。"""
        pid = self._prepared()
        self.client.post(f"/api/projects/{pid}/proposal/adopt", headers=H, data="{}",
                         content_type="application/json")
        # 模擬使用者手改片名（title_source → "user"）
        tr = self.client.put(f"/api/projects/{pid}/title", headers=H, json={"title": "我的自訂片名"})
        self.assertEqual(tr.status_code, 200)
        r = self.client.patch(f"/api/projects/{pid}/proposal", headers=H, json={
            "title": "提案新片名", "duration_seconds": 30, "style": "動畫"})
        self.assertEqual(r.status_code, 200)
        plan = self.plan(pid)
        self.assertEqual(plan["title"], "我的自訂片名")      # 手改片名不被覆蓋
        self.assertEqual(float(plan["duration_seconds"]), 30.0)  # 片長跟隨提案
        self.assertEqual(plan["style"], "動畫")              # 風格跟隨提案

    def test_patch_fields(self):
        pid = self._prepared()
        r = self.client.patch(f"/api/projects/{pid}/proposal", headers=H,
                              json={"title": "公園的等待", "tone": "溫暖", "duration_seconds": 60,
                                    "logline": "改過的大綱。", "synopsis": ["一", "二", "三", "四"]})
        self.assertEqual(r.status_code, 200)
        prop = r.get_json()["plan"]["proposal"]
        self.assertEqual(prop["title"], "公園的等待")
        self.assertEqual(prop["tone"], "溫暖")
        self.assertEqual(prop["duration_seconds"], 60)
        self.assertEqual(prop["synopsis"], ["一", "二", "三", "四"])
        self.assertIn("edited_at", prop)

    def test_patch_validation(self):
        pid = self._prepared()
        r = self.client.patch(f"/api/projects/{pid}/proposal", headers=H, json={"duration_seconds": "abc"})
        self.assertEqual(r.status_code, 400)
        r = self.client.patch(f"/api/projects/{pid}/proposal", headers=H, json={"synopsis": "not-a-list"})
        self.assertEqual(r.status_code, 400)
        r = self.client.patch(f"/api/projects/{pid}/proposal", headers=H, json={"characters": "x"})
        self.assertEqual(r.status_code, 400)


class ProposalScriptPromptTest(NoviceBase):
    def test_script_prompt_contains_proposal(self):
        """劇本生成時把提案的 logline／synopsis／tone 一併送入 prompt。"""
        r = self.create(key=f"k-{time.time_ns()}", duration="auto", style="auto")
        pid = r.get_json()["plan"]["id"]
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_PROPOSAL):
            jid = self.client.post(f"/api/projects/{pid}/proposal/jobs", headers=H).get_json()["job"]["id"]
            self.wait_job(jid)
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_SCRIPT) as mchat:
            jid2 = self.client.post(f"/api/projects/{pid}/script/jobs", headers=H).get_json()["job"]["id"]
            self.assertEqual(self.wait_job(jid2).get("state"), "succeeded")
        prompt = mchat.call_args[0][2][0]["content"]
        self.assertIn("創作提案（已核可的創作方向", prompt)
        self.assertIn("等你回來的那一天", prompt)
        self.assertIn("溫馨治癒", prompt)
        self.assertIn("一隻柴犬每天跑到公園", prompt)
        self.assertIn("他們再次一起奔跑在草地上", prompt)

    def test_style_auto_uses_proposal_style_in_prompt(self):
        """智慧風格 → 劇本 prompt 用提案風格（不出現「智慧」字樣）。"""
        r = self.create(key=f"k-{time.time_ns()}", style="auto")
        pid = r.get_json()["plan"]["id"]
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_PROPOSAL):
            jid = self.client.post(f"/api/projects/{pid}/proposal/jobs", headers=H).get_json()["job"]["id"]
            self.wait_job(jid)
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_SCRIPT) as mchat:
            jid2 = self.client.post(f"/api/projects/{pid}/script/jobs", headers=H).get_json()["job"]["id"]
            self.wait_job(jid2)
        prompt = mchat.call_args[0][2][0]["content"]
        self.assertIn("視覺風格：動畫", prompt)
        self.assertNotIn("視覺風格：智慧", prompt)


class EffectiveStyleTest(NoviceBase):
    """R1 F2：智慧風格時 prompt 用提案值，無提案回退「電影感寫實」；不出現「智慧」字樣。"""

    def test_effective_style_precedence(self):
        from reach_video import pipeline as pl
        self.assertEqual(pl.effective_style({"style_auto": True,
                                             "proposal": {"style": "紀錄片"}}), "紀錄片")
        self.assertEqual(pl.effective_style({"style_auto": True, "proposal": {}}), "電影感寫實")
        self.assertEqual(pl.effective_style({"style_auto": True}), "電影感寫實")  # 舊專案／提案前
        self.assertEqual(pl.effective_style({"style_auto": False, "style": "動畫"}), "動畫")

    def test_compile_prompt_uses_effective_style(self):
        from reach_video import pipeline as pl
        shot = {"positive_prompt": "a dog", "camera": "locked"}
        out = pl.compile_prompt(shot, {"style_auto": True, "proposal": {"style": "復古"}, "ratio": "16:9"})
        self.assertIn("style: 復古", out)
        self.assertNotIn("智慧", out)

    def test_character_prompt_uses_proposal_style(self):
        """角色設定圖 prompt：智慧風格跟隨提案（不出現「智慧」），不需要主角流程不變。"""
        pid = self._prepared()
        captured = {}

        def fake_image(provider, model, prompt, **kw):
            captured["prompt"] = prompt
            return {"b64": base64.b64encode(b"\x89PNG fake").decode()}

        with mock.patch.object(self.appmod.providers, "image", side_effect=fake_image), \
             mock.patch.object(self.appmod, "image_size_allowed", return_value=None):
            r = self.client.post(f"/api/projects/{pid}/characters", headers=H,
                                 json={"name": "豆豆", "description": "黃金獵犬"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("動畫", captured["prompt"])  # LLM_PROPOSAL.style（智慧 → 跟隨提案）
        self.assertNotIn("智慧", captured["prompt"])


class ProposalPermissionsTest(NoviceBase):
    """權限比照既有寫入路由：_ws_reverify → ws.authorize → 非成員 404、viewer 403。
    （手法比照 tests/test_bgjobs_p0.py：test_request_context 直接呼叫 view 函數，
    mock _dev_anonymous＋authorize；不接 PG。）"""

    def _prep(self):
        r = self.create(key=f"k-{time.time_ns()}")  # 不帶 auto_proposal：不觸發 worker
        pid = r.get_json()["plan"]["id"]
        # JSON 模式的 plan 無 workspace_id（_ws_reverify 先打 404）→ 補一個，
        # 讓 ws.authorize（patched）決定 404／403
        plan = self.store.load_project(pid)
        plan["workspace_id"] = "w_1234567890"
        from reach_video.store import _atomic_write
        _atomic_write(self.store.PROJECTS / f"{pid}.json", plan)
        return pid

    def _assert_authz(self, status):
        pid = self._prep()
        ws = self.appmod.ws
        calls = [("POST", f"/api/projects/{pid}/proposal/jobs", self.appmod.api_proposal_job_create),
                 ("POST", f"/api/projects/{pid}/proposal/adopt", self.appmod.api_proposal_adopt),
                 ("PATCH", f"/api/projects/{pid}/proposal", self.appmod.api_proposal_patch)]
        for method, path, view in calls:
            with self.appmod.app.test_request_context(path, method=method, json={}), \
                    mock.patch.object(self.appmod.iam_http, "_dev_anonymous", return_value=False), \
                    mock.patch.object(ws, "authorize", side_effect=ws.AuthzError(status, "x")):
                with self.assertRaises(ws.AuthzError) as cm:
                    view(pid)
                self.assertEqual(cm.exception.status, status, path)

    def test_non_member_404(self):
        self._assert_authz(404)

    def test_viewer_403(self):
        self._assert_authz(403)


class OldProjectUnchangedTest(NoviceBase):
    def test_no_proposal_old_flow_intact(self):
        """舊專案（無 proposal）——GET 正常、無 active proposal job、auto_script 照舊。"""
        r = self.create(key=f"k-{time.time_ns()}")
        pid = r.get_json()["plan"]["id"]
        g = self.client.get(f"/api/projects/{pid}", headers=H).get_json()
        self.assertIsNone(g.get("active_proposal_job"))
        self.assertNotIn("proposal", g["plan"])
        with mock.patch.object(self.appmod.providers, "chat", return_value=LLM_SCRIPT):
            jid = self.client.post(f"/api/projects/{pid}/script/jobs", headers=H).get_json()["job"]["id"]
            self.assertEqual(self.wait_job(jid).get("state"), "succeeded")


if __name__ == "__main__":
    unittest.main()
