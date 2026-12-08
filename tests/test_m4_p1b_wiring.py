"""M4 預授權 P1b（社長裁示 2026-12-09）：入口接線＋X-Preauth-Would＋approval／allowance。

規則（裁示 §2）：每個入口一條測試——
- shadow：該入口的生成請求會寫入 would-deny 紀錄（status='rejected' AND
  error_code='quota_exceeded'），runbook §4 查詢必須查到；回應帶 X-Preauth-Would。
- enforce：Provider 呼叫次數＝0（428 approval_required／429 quota_exceeded）。

環境：TEST_DATABASE_URL 隔離 PG；REACH_DATA_DIR 暫存；不啟 server、不碰 35350。
"""
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
PW = "correct-horse-battery"
_PNG_B64 = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJ"
            "AAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
_SHOT = {"beat": "建立", "framing": "fx", "camera": "locked", "action": "fx",
         "lighting": "fx", "positive_prompt": "fx prompt", "character_ids": ["C1"]}
_SHOTS_ARR = json.dumps([_SHOT for _ in range(6)], ensure_ascii=False)
_SHOTS_OBJ = json.dumps({"beats": [{"beat": "建立", "description": "fx"}],
                         "shots": [_SHOT for _ in range(6)]}, ensure_ascii=False)
H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}


def _env(**extra):
    base = {"REACH_DATA_DIR": tempfile.mkdtemp(prefix="reach_m4p1b_"),
            "REACH_MOCK_CHAT": "mock", "APP_ENV": "production",
            "GEN_PREAUTH_MODE": "shadow", "PREAUTH_BYPASS": "", "PAT_ENABLED": "true"}
    base.update(extra)
    return base


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class P1bWiringTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._data = Path(tempfile.mkdtemp(prefix="reach_m4p1b_data_"))
        cls._env = mock.patch.dict(os.environ, {"DATABASE_URL": TEST_URL, "APP_ENV": "production",
                                                "REACH_DATA_DIR": str(cls._data)})
        cls._env.start()
        from reach_video.iam import db, service
        import app as appmod
        from reach_video import providers

        cls.db = db
        cls.service = service
        cls.appmod = appmod
        cls.providers = providers
        db.migrate()
        cls.client = appmod.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls._env.stop()

    def setUp(self):
        with self.db.tx() as cur:
            cur.execute("TRUNCATE users, invitations, audit_logs, access_tokens, refresh_tokens, "
                        "oauth_clients, oauth_codes, oauth_pending, oauth_grants, user_identities, "
                        "workspaces, generation_allowances, generation_requests, approval_grants, plan_budgets "
                        "RESTART IDENTITY CASCADE")
        self.appmod.iam_http._attempts.clear()
        for p in (self._data / "projects").glob("*.json"):
            p.unlink()
        for p in (self._data / "jobs").glob("*.json"):
            p.unlink()
        self.a = self.service.bootstrap_owner("a@example.com", PW)
        self._envp = mock.patch.dict(os.environ, _env())
        self._envp.start()
        self.addCleanup(self._envp.stop)
        # 登入（cookie）
        r = self.client.post("/api/auth/login", json={"email": "a@example.com", "password": PW}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        # 個人工作區
        with self.db.tx() as cur:
            cur.execute("SELECT id FROM workspaces WHERE created_by=%s AND type='personal' LIMIT 1",
                        (self.a["id"],))
            self.ws_id = cur.fetchone()["id"]
        self.pid = self._mkproject()
        from reach_video.services import preauth
        preauth.current_grant.set(None)

    # ---- fixtures ----
    def _mkproject(self) -> str:
        r = self.client.post("/api/projects", json={"idea": "P1b 接線測試的故事", "ratio": "16:9"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        return r.get_json()["plan"]["id"]

    def _shot(self, sid="S01", **extra):
        from reach_video.store import load_project, save_project
        plan = load_project(self.pid)
        shots = plan.setdefault("shots", [])
        if not any(s.get("id") == sid for s in shots):
            shots.append({"id": sid, "beat": "fx", "status": "draft", "title": "Fx",
                          "duration_seconds": 5, **extra})
            save_project(plan)
        return sid

    def _canvas_node(self, kind, node_id="N1", **extra):
        from reach_video.store import load_project, save_project
        plan = load_project(self.pid)
        node = {"id": node_id, "kind": kind, "title": "fx", "x": 0, "y": 0, "prompt": "fx prompt",
                "params": {}, "output": None, "status": "idle"}
        node.update(extra)
        canvas = plan.setdefault("canvas", {"nodes": [], "edges": []})
        canvas.setdefault("nodes", [])
        canvas["nodes"] = [n for n in canvas["nodes"] if n["id"] != node_id] + [node]
        save_project(plan)
        return node

    def _token(self):
        import secrets as _secrets
        with self.db.tx() as cur:
            cur.execute("INSERT INTO access_tokens (token_hash, kind, user_id, audience, scopes) "
                        "VALUES (%s, 'pat', %s, 'reach:api', '{}') RETURNING id",
                        ("p1b-" + _secrets.token_hex(8), self.a["id"]))
            return cur.fetchone()["id"]

    def _mkmember_client(self, role="viewer", email="v@example.com", pw="Vx-1234567890"):
        """註冊→審核→登入的成員 client（註冊預設 pending，admin 啟用後可登入）。"""
        with mock.patch.dict(os.environ, {"REGISTRATION_ENABLED": "true"}):
            r = self.client.post("/api/auth/register",
                                 json={"email": email, "password": pw, "display_name": "V"}, headers=H)
            self.assertEqual(r.status_code, 202, r.get_data(as_text=True))
        uid = self.service.list_users()[-1]["id"]
        self.service.update_user(self.a | {"system_role": "owner"}, uid, "active", None, None)
        with self.db.tx() as cur:
            cur.execute("INSERT INTO workspace_members (user_id, workspace_id, role) VALUES (%s,%s,%s)",
                        (uid, self.ws_id, role))
        c = self.appmod.app.test_client()
        r = c.post("/api/auth/login", json={"email": email, "password": pw}, headers=H)
        self.assertEqual(r.status_code, 200)
        return c

    def _allowance(self, kind="image", limit_jobs=5, token_id=None):
        with self.db.tx() as cur:
            cur.execute("INSERT INTO generation_allowances (token_id, workspace_id, kind, limit_jobs, created_by) "
                        "VALUES (%s,%s,%s,%s,%s) RETURNING id",
                        (token_id or self._token(), self.ws_id, kind, limit_jobs, self.a["id"]))
            return cur.fetchone()["id"]

    # ---- 斷言核心 ----
    def _would_deny_row(self):
        """runbook §4 would-deny 查詢（同條件）。"""
        with self.db.tx() as cur:
            cur.execute("""SELECT request_id, kind, node_kind, provider, model, status, error_code
                           FROM generation_requests
                           WHERE status = 'rejected' AND error_code = 'quota_exceeded'
                           ORDER BY id DESC LIMIT 1""")
            return cur.fetchone()

    def _wire(self, method, url, *, kind, node_kind, mock_target, mock_ret,
              expect=200, body=None, content_type=None, extra_patches=None):
        """每入口的雙段檢查：shadow → would-deny 列＋X-Preauth-Would: deny；
        enforce → mock Provider 呼叫 0 次＋428/429。

        extra_patches：[(attr, ret), ...]——同一批次套用的附屬出口
        （如 compose 的 download）。"""
        from reach_video.services import preauth

        patches = {mock_target: mock_ret}
        for t, ret in (extra_patches or []):
            patches[t] = ret
        kwargs = {"headers": H if content_type is None else {"X-Requested-With": "fetch"}}
        if content_type:
            kwargs["data"] = body
        else:
            kwargs["json"] = body if body is not None else {}
        # --- shadow 段 ---
        with mock.patch.multiple(self.providers, **{t: mock.DEFAULT for t in patches}) as natives:
            for t, ret in patches.items():
                natives[t].return_value = ret
            r = getattr(self.client, method)(url, **kwargs)
            self.assertIn(r.status_code, expect if isinstance(expect, tuple) else (expect,),
                          f"[shadow {kind}/{node_kind}] {r.status_code} {r.get_data(as_text=True)[:300]}")
            if mock_target in ("chat", "image", "tts", "video_create", "local_wan_generate"):
                natives[mock_target].assert_called()
        self.assertEqual(r.headers.get("X-Preauth-Would"), "deny",
                         f"[shadow {kind}/{node_kind}] 應標 deny（cookie 無 allowance）")
        row = self._would_deny_row()
        self.assertIsNotNone(row, f"[shadow {kind}/{node_kind}] would-deny 查詢必須命中")
        self.assertEqual(row["kind"], kind)
        self.assertEqual(row["node_kind"], node_kind)

        # --- enforce 段（清列＋清票）---
        with self.db.tx() as cur:
            cur.execute("DELETE FROM generation_requests")
        preauth.current_grant.set(None)
        with mock.patch.dict(os.environ, {"GEN_PREAUTH_MODE": "enforce"}):
            with mock.patch.multiple(self.providers, **{t: mock.DEFAULT for t in patches}) as natives:
                for t, ret in patches.items():
                    natives[t].return_value = ret
                r = getattr(self.client, method)(url, **kwargs)
                self.assertIn(r.status_code, (428, 429),
                              f"[enforce {kind}/{node_kind}] {r.status_code} {r.get_data(as_text=True)[:300]}")
                if mock_target in ("chat", "image", "tts", "video_create", "local_wan_generate"):
                    natives[mock_target].assert_not_called()
        preauth.current_grant.set(None)

    # ---- 入口逐條（裁示範圍 1）----
    def test_01_shot_image(self):
        sid = self._shot()
        self._wire("post", f"/api/projects/{self.pid}/shots/{sid}/image",
                   kind="image", node_kind="keyframe", mock_target="image",
                   mock_ret={"b64": _PNG_B64})

    def test_02_character_add(self):
        self._wire("post", f"/api/projects/{self.pid}/characters",
                   kind="image", node_kind="character_sheet", mock_target="image",
                   mock_ret={"b64": _PNG_B64}, body={"name": "Fx", "description": "P1b 角色描述"})

    def test_03_character_regenerate(self):
        from reach_video.store import load_project, save_project
        plan = load_project(self.pid)
        plan.setdefault("cast", []).append({"id": "C1", "name": "Fx", "description": "P1b",
                                            "sheet": "c1.png", "status": "draft"})
        save_project(plan)
        self._wire("post", f"/api/projects/{self.pid}/characters/C1/regenerate",
                   kind="image", node_kind="character_sheet", mock_target="image",
                   mock_ret={"b64": _PNG_B64})

    def test_04_shot_video_cloud(self):
        sid = self._shot(positive_prompt="fx")
        self._wire("post", f"/api/projects/{self.pid}/shots/{sid}/video",
                   kind="video", node_kind="shot_video", mock_target="video_create",
                   mock_ret={"task_id": "t-p1b", "state": "queued"})

    def test_05_tts(self):
        self._wire("post", f"/api/projects/{self.pid}/tts",
                   kind="audio", node_kind="tts", mock_target="tts", mock_ret=b"RIFF-fake")

    def test_06_voice_preview(self):
        self._wire("post", f"/api/projects/{self.pid}/voices/preview",
                   kind="audio", node_kind="voice_preview", mock_target="tts", mock_ret=b"RIFF-fake")

    def test_07_voice_clone(self):
        # multipart：mock voices.requests.post（upload→clone 兩段）；額度 deny 在 voices.clone 之前
        from reach_video import voices as voices_mod
        ok = mock.Mock()
        ok.json.return_value = {"base_resp": {"status_code": 0}}
        data = lambda: {"file": (io.BytesIO(b"RIFF-fake-audio"), "a.mp3")}
        with mock.patch.object(voices_mod.requests, "post", side_effect=[ok, ok]):
            r = self.client.post("/api/voices/clone", data=data(),
                                 headers={"X-Requested-With": "fetch"},
                                 content_type="multipart/form-data")
        row = self._would_deny_row()
        self.assertIsNotNone(row, "clone 的 would-deny 必須在 voices.clone 之前落列")
        self.assertEqual(row["node_kind"], "voice_clone")
        # enforce：428 且 voices.clone 未打 MiniMax
        with self.db.tx() as cur:
            cur.execute("DELETE FROM generation_requests")
        from reach_video.services import preauth
        preauth.current_grant.set(None)
        with mock.patch.dict(os.environ, {"GEN_PREAUTH_MODE": "enforce", "MINIMAX_API_KEY": "test-key"}):
            with mock.patch.object(voices_mod.requests, "post") as mpost:
                r = self.client.post("/api/voices/clone", data=data(),
                                     headers={"X-Requested-With": "fetch"},
                                     content_type="multipart/form-data")
                self.assertEqual(r.status_code, 428, r.get_data(as_text=True)[:200])
                mpost.assert_not_called()

    def test_08_script(self):
        self._wire("post", f"/api/projects/{self.pid}/script",
                   kind="text", node_kind="script", mock_target="chat", mock_ret=_SHOTS_ARR)

    def test_09_script_expand(self):
        from reach_video.store import load_project, save_project
        plan = load_project(self.pid)
        plan.setdefault("cast", []).append({"id": "C1", "name": "Fx", "description": "P1b", "status": "approved"})
        save_project(plan)
        self._wire("post", f"/api/projects/{self.pid}/script/expand",
                   kind="text", node_kind="script_expand", mock_target="chat", mock_ret=_SHOTS_OBJ)

    def test_10_director_chat(self):
        r = self.client.post(f"/api/projects/{self.pid}/director", json={"text": "fx"}, headers=H)
        conv = (r.get_json() or {}).get("conversation") or {}
        cid = conv["id"]
        self._wire("post", f"/api/projects/{self.pid}/director/{cid}/chat",
                   kind="text", node_kind="director_chat", mock_target="chat", mock_ret="好，我會這樣寫。",
                   body={"text": "fx"})

    def test_11_workbench_chat(self):
        r = self.client.post(f"/api/projects/{self.pid}/workbench", json={}, headers=H)
        sid = (r.get_json() or {}).get("session", {}).get("id")
        self.assertTrue(sid, r.get_data(as_text=True)[:200])
        self._wire("post", f"/api/projects/{self.pid}/workbench/{sid}/chat",
                   kind="text", node_kind="workbench_chat", mock_target="chat", mock_ret="好。",
                   body={"text": "fx"})

    def test_12_workbench_shot_image(self):
        r = self.client.post(f"/api/projects/{self.pid}/workbench", json={}, headers=H)
        sid = (r.get_json() or {}).get("session", {}).get("id")
        self.assertTrue(sid, r.get_data(as_text=True)[:200])
        from reach_video.store import load_project, save_project
        plan = load_project(self.pid)
        ss = self.appmod._wb(plan)["sessions"][sid]
        ss.setdefault("shots", []).append({"id": "W1", "title": "Fx", "status": "draft",
                                           "prompt": "fx prompt"})
        save_project(plan)
        self._wire("post", f"/api/projects/{self.pid}/workbench/{sid}/shots/0/image",
                   kind="image", node_kind="workbench_image", mock_target="image",
                   mock_ret={"b64": _PNG_B64})

    def _wire_canvas(self, kind, *, mock_target, mock_ret, body=None):
        self._canvas_node(kind)
        url = f"/api/projects/{self.pid}/canvas/run"
        self._wire("post", url, kind=kind, node_kind=f"canvas_{kind}", mock_target=mock_target,
                   mock_ret=mock_ret, body=body or {"node_id": "N1"})

    def test_13_canvas_text(self):
        self._wire_canvas("text", mock_target="chat", mock_ret="畫布文字")

    def test_14_canvas_image(self):
        self._wire_canvas("image", mock_target="image", mock_ret={"b64": _PNG_B64})

    def test_15_canvas_audio(self):
        self._wire_canvas("audio", mock_target="tts", mock_ret=b"RIFF-fake")

    def test_16_canvas_video(self):
        self._wire_canvas("video", mock_target="video_create", mock_ret={"task_id": "t-p1b", "state": "queued"})

    def test_17_audio_plan(self):
        # compose 節點需上游 video 剪輯片段：節點輸出檔＋ffprobe mock
        from reach_video.store import load_project, save_project
        self._canvas_node("video", node_id="NV", output={"file": "fx.mp4", "type": "video", "status": "done"})
        self._canvas_node("compose", node_id="NC")
        plan = load_project(self.pid)
        canvas = plan["canvas"]
        canvas["edges"] = [{"from": "NV", "to": "NC"}]
        (self.appmod.media_dir(self.pid) / "fx.mp4").write_bytes(b"RIFF-fake-mp4")
        save_project(plan)
        roles_clips = json.dumps({"roles": [{"id": "narrator", "name": "旁白", "voice_id": "male-qn-qingse",
                                             "speed": 1.0, "emotion": "", "reason": "fx"}],
                                  "clips": []}, ensure_ascii=False)
        with mock.patch.object(self.appmod, "_ffprobe", lambda p: (5.0, True, (1280, 720))):
            self._wire("post", f"/api/projects/{self.pid}/canvas/NC/audio-plan",
                       kind="text", node_kind="audio_plan", mock_target="chat", mock_ret=roles_clips)

    def test_18_compose_tts(self):
        # compose 的台詞 TTS（compose_tts）：ffmpeg 二進位 mock，只驗 TTS 出口的票
        from reach_video.store import load_project, save_project
        self._canvas_node("video", node_id="NV", output={"file": "fx.mp4", "type": "video", "status": "done"})
        self._canvas_node("compose", node_id="NC")
        plan = load_project(self.pid)
        canvas = plan["canvas"]
        canvas["edges"] = [{"from": "NV", "to": "NC"}]
        (self.appmod.media_dir(self.pid) / "fx.mp4").write_bytes(b"RIFF-fake-mp4")
        node = next(n for n in canvas["nodes"] if n["id"] == "NC")
        node["params"] = {"clips": [{"id": "NV", "lines": [{"role": "narrator", "text": "fx 台詞"}]}]}
        save_project(plan)
        plan["voices"] = {"roles": [{"id": "narrator", "name": "旁白", "voice_id": "male-qn-qingse"}]}
        save_project(plan)
        with mock.patch.object(self.appmod, "_ffprobe", lambda p: (5.0, True, (1280, 720))), \
             mock.patch.object(self.appmod, "_ffbin", return_value="/usr/bin/true"):
            self._wire("post", f"/api/projects/{self.pid}/canvas/run",
                       kind="audio", node_kind="compose_tts", mock_target="tts", mock_ret=b"RIFF-fake",
                       body={"node_id": "NC"}, expect=(200, 400))  # ffmpeg 可成功可失敗；斷言點＝TTS 出口有票

    # ---- 背景 worker 帶票 ----
    def test_19_worker_grant_crosses_thread(self):
        """thread 不繼承 contextvar：adopt_grant 後 video 票可過 chat 出口（KIND_COMPAT）；
        無票對照 → preauth_required。"""
        from reach_video.services import preauth
        tk = self._token()
        self._allowance(kind="video", limit_jobs=3, token_id=tk)
        with mock.patch.dict(os.environ, {"GEN_PREAUTH_MODE": "enforce"}):
            grant = preauth.authorize_generation(
                "video", "local-wan", "wan2.2-ti2v-5b", principal=f"user:{self.a['id']}",
                user_id=self.a["id"], token_id=tk, workspace_id=self.ws_id,
                project_id=self.pid)
            self.assertIsNotNone(grant.authorized_by)
            errs = {}

            def run(code):
                if code == "adopt":
                    preauth.adopt_grant(grant)
                try:
                    self.providers.chat("aliyun", "qwen3.7-plus", [{"role": "user", "content": "x"}])
                    errs[code] = "ok"
                except self.providers.ProviderError as exc:
                    errs[code] = exc.code

            for code in ("adopt", "none"):
                t = threading.Thread(target=run, args=(code,))
                t.start()
                t.join()
        self.assertEqual(errs["adopt"], "ok", "worker 帶票：chat 出口應放行（video 票相容 chat）")
        self.assertNotEqual(errs["none"], "ok", "無票對照：chat 出口不得放行")

    def test_20_director_turn_entry(self):
        """Director turn 入口：cookie 無票 → 428；worker 不啟動（0 chat 呼叫）。"""
        from reach_video.services import authz as svc_authz, director as svc_director
        from reach_video.services import preauth
        dp = svc_director.create_project(svc_authz.principal_from_user(self.a), title="p1b")
        conv = svc_director.create_conversation(svc_authz.principal_from_user(self.a), dp["id"])
        with mock.patch.dict(os.environ, {"GEN_PREAUTH_MODE": "enforce"}):
            with mock.patch.object(self.providers, "chat", return_value="mock") as mp:
                r = self.client.post(f"/api/director/projects/{dp['id']}/conversations/{conv['id']}/turns",
                                     json={"text": "fx"}, headers=H)
                self.assertEqual(r.status_code, 428, r.get_data(as_text=True)[:300])
                time.sleep(0.2)
                mp.assert_not_called()

    # ---- 裁示 7：GET /api/jobs/<jid> 輪詢限 write ----
    def test_21_job_poll_viewer_no_poll(self):
        """viewer 只讀本地狀態、不觸發 video_poll（裁示 7 行為變更）；editor 輪詢照常。"""
        import uuid as _uuid
        self._job_id = _uuid.uuid4().hex[:12]
        sid = self._shot(positive_prompt="fx")
        job = {"id": self._job_id, "kind": "video", "provider": "volcano", "model": "m",
               "project_id": self.pid, "shot_id": sid, "task_id": "t-x", "state": "queued",
               "created_at": "2026-12-09 00:00:00"}
        self.appmod.save_job(job)
        viewer = self._mkmember_client(role="viewer")
        with mock.patch.object(self.providers, "video_poll") as mp:
            r = viewer.get(f"/api/jobs/{self._job_id}", headers=H)
            self.assertEqual(r.status_code, 200)
            mp.assert_not_called()
            self.assertEqual(r.get_json()["job"]["state"], "queued", "viewer 只讀本地狀態")

    # ---- 裁示範圍 3：額度發放 API（2026-12-09 PR 審閱裁示：僅 system:admin）----
    def test_30_allowance_grant_admin_only(self):
        # 非 admin（viewer 帳號）→ 403
        c2 = self._mkmember_client(role="viewer")
        r = c2.post("/api/settings/allowances", json={"token_id": 1, "workspace_id": self.ws_id,
                                                      "kind": "image", "limit_jobs": 3}, headers=H)
        self.assertEqual(r.status_code, 403)
        # 工作區擁有者（非 admin）發「自己的個人工作區」→ 403（owner 條件移除）
        c3 = self._mkmember_client(role="editor", email="w@example.com", pw="Wx-1234567890")
        with self.db.tx() as cur:
            cur.execute("SELECT id FROM workspaces WHERE created_by=%s AND type='personal' "
                        "ORDER BY id DESC LIMIT 1", (self.service.list_users()[-1]["id"],))
            own_ws = cur.fetchone()["id"]
        r = c3.post("/api/settings/allowances", json={"token_id": self._token(), "workspace_id": own_ws,
                                                      "kind": "image", "limit_jobs": 3}, headers=H)
        self.assertEqual(r.status_code, 403, "擁有者非 admin 不得發額度（裁示）")
        # admin（bootstrap owner）→ 201
        r = self.client.post("/api/settings/allowances", json={"token_id": self._token(), "workspace_id": self.ws_id,
                                                               "kind": "image", "limit_jobs": 3}, headers=H)
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        aid = r.get_json()["allowance_id"]
        # 撤銷同樣僅 admin：非 admin 撤 → 403（授權層擋下，row 存在也一樣）
        r = c3.delete(f"/api/settings/allowances/{aid}", headers=H)
        self.assertEqual(r.status_code, 403, "撤銷限 admin（裁示）")
        # 列表
        r = self.client.get("/api/settings/allowances", headers=H)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.get_json()["allowances"]), 1)
        # 剩餘（composer 資料源——後端計算）
        r = self.client.get("/api/settings/preauth", headers=H)
        self.assertEqual(r.get_json()["remaining"]["image"], 3)
        # 撤銷
        r = self.client.delete(f"/api/settings/allowances/{aid}", headers=H)
        self.assertEqual(r.status_code, 200)
        r = self.client.get("/api/settings/preauth", headers=H)
        self.assertIsNone(r.get_json()["remaining"]["image"], "撤銷後剩餘回 None（需核准）")

    # ---- 裁示範圍 4：單次核准全流程（enforce）----
    def test_31_approval_flow_once(self):
        """enforce：無額度 → 428（request_id）→ 核准 → 重送同 body 成功；再送一次 → 428（一次性）。"""
        sid = self._shot()
        url = f"/api/projects/{self.pid}/shots/{sid}/image"
        with mock.patch.dict(os.environ, {"GEN_PREAUTH_MODE": "enforce"}):
            with mock.patch.object(self.providers, "image", return_value={"b64": _PNG_B64}) as mp:
                r = self.client.post(url, json={}, headers=H)
                self.assertEqual(r.status_code, 428, r.get_data(as_text=True)[:300])
                self.assertEqual(r.get_json()["code"], "approval_required")
                gr = r.get_json()["request_id"]
                mp.assert_not_called()
                # Bearer 不得自行核准：用 PAT 打 approve → 403
                from reach_video.iam import tokens as iam_tokens
                pat, _row = iam_tokens.create_pat(self.a["id"], name="p1b",
                                                  scopes=["project:read"], ttl_days=1)
                r = self.client.post(f"/api/projects/{self.pid}/generation-requests/{gr}/approve",
                                     headers={"X-Requested-With": "fetch", "Content-Type": "application/json",
                                              "Authorization": f"Bearer {pat}"})
                self.assertEqual(r.status_code, 403, "Bearer token 不得自行核准（社長裁示）")
                # Cookie 核准 → 200
                r = self.client.post(f"/api/projects/{self.pid}/generation-requests/{gr}/approve", headers=H)
                self.assertEqual(r.status_code, 200, r.get_data(as_text=True)[:300])
                # 重送同 body → consume approval → 生成
                r = self.client.post(url, json={}, headers=H)
                self.assertEqual(r.status_code, 200, r.get_data(as_text=True)[:300])
                mp.assert_called_once()
                # 再送一次（approval 已用）→ 428
                r = self.client.post(url, json={}, headers=H)
                self.assertEqual(r.status_code, 428)

    def test_32_reject_marks_rejected(self):
        """拒絕：pending → rejected（保留紀錄）。"""
        with mock.patch.dict(os.environ, {"GEN_PREAUTH_MODE": "enforce"}):
            r = self.client.post(f"/api/projects/{self.pid}/shots/S01/image", json={}, headers=H)
            self.assertEqual(r.status_code, 428)
            gr = r.get_json()["request_id"]
            r = self.client.post(f"/api/projects/{self.pid}/generation-requests/{gr}/reject", headers=H)
            self.assertEqual(r.status_code, 200)
            with self.db.tx() as cur:
                cur.execute("SELECT status FROM generation_requests WHERE request_id = %s", (gr,))
                self.assertEqual(cur.fetchone()["status"], "rejected")

    def test_33_approve_reject_scoped_to_project(self):
        """IDOR 防護（PR 審閱）：pid 與 gr_id 不符 → 404，不透露存在；approval_grants 無新增。"""
        # 專案 B（同一使用者對兩專案皆有 write）
        rb = self.client.post("/api/projects", json={"idea": "B 專案", "ratio": "16:9"}, headers=H)
        pid_b = rb.get_json()["plan"]["id"]
        with mock.patch.dict(os.environ, {"GEN_PREAUTH_MODE": "enforce"}):
            r = self.client.post(f"/api/projects/{pid_b}/shots/S01/image", json={}, headers=H)
            self.assertEqual(r.status_code, 428)
            gr_b = r.get_json()["request_id"]
        # 用專案 A 的 pid 核准／拒絕專案 B 的 gr → 404
        with self.db.tx() as cur:
            before = cur.execute("SELECT count(*) AS n FROM approval_grants").fetchone()["n"]
        r = self.client.post(f"/api/projects/{self.pid}/generation-requests/{gr_b}/approve", headers=H)
        self.assertEqual(r.status_code, 404, "跨專案 gr_id 不得核准")
        r = self.client.post(f"/api/projects/{self.pid}/generation-requests/{gr_b}/reject", headers=H)
        self.assertEqual(r.status_code, 404, "跨專案 gr_id 不得拒絕")
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM approval_grants")
            self.assertEqual(cur.fetchone()["n"], before, "404 路徑不得產生 approval_grants")
            cur.execute("SELECT status FROM generation_requests WHERE request_id = %s", (gr_b,))
            self.assertEqual(cur.fetchone()["status"], "pending_approval", "跨專案打點不變更狀態")
        # GET 清單只列該專案：A 的清單不含 B 的請求
        r = self.client.get(f"/api/projects/{self.pid}/generation-requests", headers=H)
        ids = [x["request_id"] for x in r.get_json()["requests"]]
        self.assertNotIn(gr_b, ids, "清單不得混入他專案請求")
        # 正確 pid → 核准成功
        r = self.client.post(f"/api/projects/{pid_b}/generation-requests/{gr_b}/approve", headers=H)
        self.assertEqual(r.status_code, 200)


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class ComfyPreauthConcurrencyTest(unittest.TestCase):
    """R2（P1b）：comfyui._PREAUTH_REQUIRED 模組旗標跨執行緒競態——
    改 contextvar 後，_comfy（gated）與並發直接 _req（ungated）互不污染。"""

    def test_concurrent_gate_isolation(self):
        from reach_video import comfyui
        from reach_video.providers import _comfy

        seen = {}
        barrier = threading.Barrier(2, timeout=5)

        class _Resp:
            status_code = 200
            def json(self):
                return {"name": "fx.png", "sub": "", "file": {"file_id": "f1"}}

        def fake_request(method, url, **kw):
            barrier.wait()  # 兩執行緒的 HTTP 同時在飛——舊模組旗標會在此互相污染
            seen[threading.get_ident()] = comfyui._PREAUTH_REQUIRED.get()
            return _Resp()

        def gated():
            _comfy("comfyfx", comfyui.upload_image, "data:image/png;base64,AAAA", comfyui.DEFAULT_PROVIDER)

        def ungated():
            comfyui.upload_image("data:image/png;base64,AAAA", comfyui.DEFAULT_PROVIDER)

        with mock.patch.object(comfyui.requests, "request", side_effect=fake_request):
            ta = threading.Thread(target=gated)
            tb = threading.Thread(target=ungated)
            ta.start(); tb.start(); ta.join(5); tb.join(5)
        self.assertEqual(sorted(seen.values()), [False, True],
                         "R2：gated 執行緒看到 True、ungated 看到 False（contextvar 隔離；模組旗標會互相覆寫）")


if __name__ == "__main__":
    unittest.main()