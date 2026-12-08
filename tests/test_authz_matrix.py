"""D16c：S2 授權矩陣測試（設計 docs/design/s2-workspace-ownership.md §7c/§11）。

四帳號：A=owner（T1 團隊）、B=editor、C=viewer、D=非成員；A/B 各有 personal。
涵蓋：嚴格 404（D34：狀態碼＋body 一致）、角色分流 403、建立者維度（job cancel／
voice 使用）、hard delete、to-project 目標授權、reset-notice ack（self、版本 CAS）。
環境：隔離 PG（TEST_DATABASE_URL）；不啟真 server、不碰 35350。
"""
import io
import json
import re
import os
import unittest
from pathlib import Path
from unittest import mock

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
H = {"X-Requested-With": "fetch"}
PW = "correct-horse-battery"

# SKL-01：矩陣用最小合法 S3 逐鏡塊（成功分支 fixture）
_SB_FX_TEXT = ("【鏡頭 9-01｜3.5s｜近景｜固定】\n"
               "【場景】Fx 碼頭 - 深夜\n"
               "【畫面】Fx 人物站定。\n"
               "【資產】@Fx人物\n")

# D48 P2-①：非 GET 路由允許回 400 的白名單（rule, method）→ 原因（集中管理、矩陣外不得擴）。
# 401/403/404/5xx 一律視為矩陣失敗；GET 一律必須 2xx（Provider/ComfyUI 由 mock 涵蓋）。
ALLOW_400 = {
    ("/api/voices/clone", "POST"):
        "multipart 上傳——矩陣的 json body 必得 400「請選擇音檔」；voice:clone 登入者皆可用",
    ("/api/comfy/workflows", "POST"):
        "multipart 上傳（file/id/kind）——json body 必得 400；非 admin 已由 gate 403 擋下",
    ("/api/projects/<pid>/canvas/run", "POST"):
        "compose 節點無已生成影片輸入——資源語義 400，授權（project:write）已通過",
    ("/api/projects/<pid>/canvas/<nid>/audio-plan", "POST"):
        "compose 節點無影片剪輯片段——資源語義 400，授權（project:write）已通過",
    ("/api/auth/tokens", "POST"):
        "json body 無 name/scopes——參數語義 400；self 授權已通過（PAT 建立語義另測於 M2a 案例）",
    ("/api/auth/password", "POST"):
        "json body 無 current/new——參數語義 400；self 授權已通過（矩陣不改動任何角色密碼）",
    ("/api/auth/reset-notice-ack", "POST"):
        "json body 無有效 notice id——參數語義 400；self 授權已通過（ack 語義另測於 D28 案例）",
    ("/api/auth/oauth/grants/revoke", "POST"):
        "json body 無 client_id——參數語義 400；self 授權已通過（撤銷語義另測於 M2c 案例）",
    ("/api/config/local", "PUT"):
        "json body 非有效設定結構——參數語義 400；system:admin 授權已由 gate 擋非 admin",
    ("/api/config/test", "POST"):
        "json body 非有效 provider 設定——參數語義 400；system:admin 授權已由 gate 擋非 admin",
    ("/api/routing", "PUT"):
        "json body 非有效路由表——參數語義 400；system:admin 授權已由 gate 擋非 admin",
    ("/api/providers", "POST"):
        "json body 非有效 provider 定義——參數語義 400；system:admin 授權已由 gate 擋非 admin",
    ("/api/projects/<pid>/canvas/<nid>/adopt", "POST"):
        "nid 非可採納節點（fixture 無對應素材）——資源語義 400；project:write 授權已通過",
    ("/api/projects/<pid>/workbench/<sid>/shots/<int:index>/image", "POST"):
        "分鏡 shot index fixture=0，生成影像需該 shot 有劇本上下文——資源語義 400；授權已通過",
    ("/api/providers/<pid>", "DELETE"):
        "fixture pid=prov000001 為內建 provider，不可刪——資源語義 400；system:admin 授權已通過",
    ("/api/projects/<pid>/visibility", "PUT"):
        "json body 無 visibility——參數語義 400；project:write 授權已通過（PUB-01 開關語義另測於 test_pub01）",
    ("/api/settings/allowances", "POST"):
        "M4 P1b：json body 無 token_id/workspace_id——參數語義 400；system:admin 授權已通過"
        "（2026-12-09 裁示：發放限 admin，owner 條件移除；發放語義另測於 test_m4_p1b_wiring）",
}


def _tmp_data():
    import tempfile

    d = Path(tempfile.mkdtemp(prefix="reach-matrix-"))
    (d / "projects").mkdir()
    (d / "jobs").mkdir()
    (d / "media").mkdir()
    (d / "director").mkdir()
    return d


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class AuthzMatrixTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._data = _tmp_data()
        cls._env = mock.patch.dict(os.environ, {
            "DATABASE_URL": TEST_URL, "APP_ENV": "production",
            "REACH_DATA_DIR": str(cls._data), "PAT_ENABLED": "true",  # M2a：token_id fixture 需 PAT
            "OAUTH_ENABLED": "true",  # M2C-10：矩陣含 /api/admin/oauth/clients（OAuth 開關預設 false）
        })
        cls._env.start()
        from reach_video.iam import db
        import app as appmod
        from reach_video import config, store, voices, providers

        cls.db = db
        cls.appmod = appmod
        cls.service = __import__("reach_video.iam.service", fromlist=["x"])
        cls.wsmod = __import__("reach_video.workspace", fromlist=["x"])
        # config.DATA 是 import 時綁定；discover 中 app 可能先被其他模組以預設 data/ import
        # → 直接 patch 各模組的指名綁定（與 test_adopt 的 store patch 同手法）
        cls._paths = mock.patch.multiple(
            appmod, DATA=cls._data, PROJECTS=cls._data / "projects")
        cls._paths.start()
        cls._store_paths = mock.patch.multiple(
            store, PROJECTS=cls._data / "projects",
            JOBS=cls._data / "jobs", MEDIA=cls._data / "media",
            DIRECTOR=cls._data / "director")
        cls._store_paths.start()
        cls._voice_paths = mock.patch.object(voices, "DATA", cls._data)
        cls._voice_paths.start()
        # D48 P2-①：GET 成功分支嚴格 2xx 的前提——外部 Provider 一律 mock
        #（job fixture 為 queued，若真打 video_poll 會依賴外網／逾時）
        cls._poll_mock = mock.patch.object(providers, "video_poll",
                                           lambda *a, **k: {"state": "running"})
        cls._poll_mock.start()
        # 生成類路由（characters/canvas/wb）的 Provider 圖像生成一律 mock：
        # 成功分支須 2xx，不得依賴外網（D48 P2-①）
        cls._img_mock = mock.patch.object(
            providers, "image",
            lambda *a, **k: {"b64": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJ"
                                    "AAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="})
        cls._img_mock.start()
        # LLM 文字生成一律 mock；依 prompt 分流——script 重寫要 JSON 陣列（≥3 鏡頭）、
        # script/expand 要 {"beats", "shots"} 物件、director chat 只回文字
        shot = {"beat": "建立", "framing": "fx 景別", "camera": "locked", "action": "fx 動作",
                "lighting": "fx 光線", "positive_prompt": "fx prompt", "character_ids": ["C1"]}
        shots_arr = json.dumps([shot for _ in range(6)], ensure_ascii=False)
        shots_obj = json.dumps({"beats": [{"beat": "建立", "description": "fx"}],
                                "shots": [shot for _ in range(6)]}, ensure_ascii=False)
        cls._chat_mock = mock.patch.object(
            providers, "chat",
            lambda provider, model, msgs, **k:
                shots_arr if "JSON 陣列" in msgs[-1]["content"] else shots_obj)
        cls._chat_mock.start()
        # 影片生成送件（volcano/minimax 雲端）一律 mock
        cls._vcreate_mock = mock.patch.object(
            providers, "video_create",
            lambda *a, **k: {"task_id": "t-mock", "state": "queued"})
        cls._vcreate_mock.start()
        # TTS（配音／試聽）一律 mock
        cls._tts_mock = mock.patch.object(
            providers, "tts", lambda *a, **k: b"RIFFfake-mp3-bytes-for-matrix")
        cls._tts_mock.start()
        db.migrate()
        # 缺政策宣告 → 直接失敗（D16a）
        appmod.ws.verify_route_declarations(appmod.app)
        # D16a：每條非白名單路由都必須有政策（verify 已驗）；統計未覆蓋工廠的路由
        cls.declared = dict(appmod.ws.POLICIES)

    @classmethod
    def tearDownClass(cls):
        cls._poll_mock.stop()
        cls._img_mock.stop()
        cls._chat_mock.stop()
        cls._vcreate_mock.stop()
        cls._tts_mock.stop()
        cls._voice_paths.stop()
        cls._store_paths.stop()
        cls._paths.stop()
        cls._env.stop()

    def setUp(self):
        with self.db.tx() as cur:
            cur.execute("TRUNCATE users, invitations, audit_logs RESTART IDENTITY CASCADE")
        for p in (self._data / "projects").glob("*.json"):
            p.unlink()
        for p in (self._data / "jobs").glob("*.json"):
            p.unlink()
        self.http = self.appmod.iam_http
        self.http._attempts.clear()
        self.c = self.appmod.app.test_client()
        # A：owner（有 T1 團隊）；B：editor；C：viewer；D：非成員（僅 personal）
        self.a = self.service.bootstrap_owner("a@example.com", PW)
        self.uid = {"A": self.a["id"]}
        self.personal = {}
        for name, email in (("B", "b@example.com"), ("C", "c@example.com"), ("D", "d@example.com")):
            inv = self.service.create_invitation(self.a | {"system_role": "owner"}, email, "member")
            u = self.service.redeem(inv["token"], PW)
            self.uid[name] = u["id"]
        # 登入（同時確保 personal workspace）
        self.clients = {}
        for name, email in (("A", "a@example.com"), ("B", "b@example.com"),
                            ("C", "c@example.com"), ("D", "d@example.com")):
            c = self.appmod.app.test_client()
            r = c.post("/api/auth/login", json={"email": email, "password": PW}, headers=H)
            assert r.status_code == 200, r.get_json()
            self.clients[name] = c
            with self.db.tx() as cur:
                cur.execute(
                    "SELECT w.id FROM workspaces w JOIN workspace_members m ON m.workspace_id=w.id "
                    "WHERE m.user_id=%s AND w.type='personal'", (self.uid[name],))
                row = cur.fetchone()
                self.personal[name] = row["id"]
        # T1 團隊：A=owner、B=editor、C=viewer、D 非成員（S2b 前先以 fixture 直接建）
        with self.db.tx() as cur:
            cur.execute(
                "INSERT INTO workspaces (type, name, created_by) VALUES ('team', 'T1', %s) RETURNING id",
                (self.uid["A"],))
            self.team = cur.fetchone()["id"]
            for name, role in (("A", "owner"), ("B", "editor"), ("C", "viewer")):
                cur.execute(
                    "INSERT INTO workspace_members (workspace_id, user_id, role) VALUES (%s, %s, %s)",
                    (self.team, self.uid[name], role))

    # ------------------------------------------------------------- helpers
    def login_as(self, name):
        c = self.clients[name]
        return c

    def mk_project(self, name, wid=None):
        c = self.clients[name]
        body = {"idea": "雨夜紙鶴", "title": f"P-{name}"}
        if wid:
            body["workspace_id"] = wid
        r = c.post("/api/projects", json=body, headers=H)
        assert r.status_code == 200, r.get_json()
        return r.get_json()["plan"]

    def team_project(self):
        """A 建立 team 專案（直接寫檔指 workspace，模擬 S2b 後的狀態）。"""
        c = self.clients["A"]
        r = c.post("/api/projects", json={"idea": "團隊專案", "workspace_id": self.team}, headers=H)
        assert r.status_code == 200, r.get_json()
        return r.get_json()["plan"]

    # ------------------------------------------------------------- personal 隔離
    def test_personal_isolation_between_users(self):
        pa = self.mk_project("A")  # A personal
        for name in ("B", "C", "D"):
            r = self.clients[name].get(f"/api/projects/{pa['id']}", headers=H)
            self.assertEqual(r.status_code, 404, name)
            body = r.get_json()
            self.assertEqual(body, {"error": "找不到專案"}, f"404 body 須一致（{name}）")
        lists = {n: self.clients[n].get("/api/projects", headers=H).get_json()["projects"]
                 for n in ("A", "B")}
        self.assertEqual([p["id"] for p in lists["A"]], [pa["id"]])
        self.assertEqual(lists["B"], [], "B 不可見 A 的 personal 專案")

    def test_not_found_body_matches_missing_resource(self):
        """D34：非成員 404 與「資源不存在」的狀態碼＋body 完全一致。"""
        mk = self.mk_project("A")
        r_member_denied = self.clients["B"].get(f"/api/projects/{mk['id']}", headers=H)
        r_missing = self.clients["B"].get("/api/projects/000000000000", headers=H)
        self.assertEqual(r_member_denied.status_code, r_missing.status_code)
        self.assertEqual(r_member_denied.get_json(), r_missing.get_json())

    # ------------------------------------------------------------- team 角色
    def test_team_roles_matrix(self):
        tp = self.team_project()
        pid = tp["id"]
        # D（非成員）→ 404；C（viewer）讀 ✓ 寫 403；B（editor）寫 ✓ 刪 403；A 全 ✓
        self.assertEqual(self.clients["D"].get(f"/api/projects/{pid}", headers=H).status_code, 404)
        self.assertEqual(self.clients["C"].get(f"/api/projects/{pid}", headers=H).status_code, 200)
        w = self.clients["C"].patch(f"/api/projects/{pid}/shots/S01",
                                    json={"desc": "x"}, headers=H)
        self.assertEqual(w.status_code, 403, "viewer 寫 → 403")
        w = self.clients["B"].patch(f"/api/projects/{pid}/shots/S01",
                                    json={"desc": "editor 改"}, headers=H)
        self.assertEqual(w.status_code, 200, "editor 寫 → ✓")
        d = self.clients["B"].delete(f"/api/projects/{pid}", headers=H)
        self.assertEqual(d.status_code, 403, "editor 刪 → 403")
        # 建立者維度（§7c）：job cancel——發起者本人 ✓、同 workspace 他人 403
        job = {"id": "abcd1234ef01", "kind": "video", "provider": "volcano",
               "project_id": pid, "shot_id": "S01", "task_id": "t-1",
               "state": "queued", "created_at": "2026-11-30 00:00:00",
               "created_by": self.uid["B"]}
        (self._data / "jobs" / f"{job['id']}.json").write_text(json.dumps(job), encoding="utf-8")
        cancel_by_a = self.clients["A"].post(f"/api/projects/{pid}/jobs/{job['id']}/cancel", headers=H)
        self.assertEqual(cancel_by_a.status_code, 403, "owner 取消他人 job → 403")
        cancel_by_b = self.clients["B"].post(f"/api/projects/{pid}/jobs/{job['id']}/cancel", headers=H)
        self.assertEqual(cancel_by_b.status_code, 200, "發起者取消 → ✓")
        self.assertEqual(cancel_by_b.get_json()["job"]["state"], "cancelled")
        cancel_by_d = self.clients["D"].post(f"/api/projects/{pid}/jobs/{job['id']}/cancel", headers=H)
        self.assertEqual(cancel_by_d.status_code, 404, "非成員 → 404")

    def test_model_quota_clear_requires_admin(self):
        """M4（2026-12-09 社長裁示）：quota-clear 影響全站使用者看到的模型狀態
        → 由 ws.requires("self") 收緊為 system:admin（比照 POST /api/providers）。"""
        from reach_video.config import PROVIDERS
        pid = self._fx_quota_provider()  # fixture 先種 quota 紀錄（否則 clear 回 404）
        mid = PROVIDERS[pid]["models"][0]["id"]
        url = f"/api/models/{pid}/{mid}/quota-clear"
        # 一般使用者（B＝editor、C＝viewer、D＝非成員）→ 403
        for name in ("B", "C", "D"):
            r = self.clients[name].post(url, headers=H)
            self.assertEqual(r.status_code, 403, f"{name} 呼叫 quota-clear → 403")
        # 管理員（A＝bootstrap owner）→ 200（fixture 種的 quota 紀錄仍在——B/C/D 被 gate 擋，未觸及資源）
        ok = self.clients["A"].post(url, headers=H)
        self.assertEqual(ok.status_code, 200, "管理員呼叫 quota-clear → 200")
        self.assertTrue(ok.get_json().get("ok"))
        self.assertIsNotNone(ok.get_json().get("quota_at"))  # 回遮蔽後的清除時間欄位
        # 清除後再種一次（矩陣表驅動測試共用 fixture 的模型需有紀錄才回 200）
        from reach_video.config import mark_model
        mark_model(pid, mid, "quota", note="matrix fixture reseed")

    def test_shot_update_accepts_registry_comfy_endpoints(self):
        """comfy-multi＋S2a 交集：video_provider 接受註冊表 kind=comfyui 端點（local-comfy-240）
        與 local-comfy；亂值拒絕 400。授權仍走 project:write 鎖內重驗。"""
        tp = self.team_project()
        pid, sid = tp["id"], tp["shots"][0]["id"]
        from reach_video import config as cfg

        comfy_ids = {k for k, v in cfg.PROVIDERS.items() if v.get("kind") == "comfyui"}
        self.assertIn("local-comfy-240", comfy_ids, "fixture 需含 local-comfy-240（1be5238）")
        for vid in sorted(comfy_ids | {"local-comfy"}):
            r = self.clients["B"].patch(f"/api/projects/{pid}/shots/{sid}",
                                        json={"video_provider": vid}, headers=H)
            self.assertEqual(r.status_code, 200, f"{vid} 應被接受（{r.get_json()}）")
            self.assertEqual(r.get_json()["shot"]["video_provider"], vid)
        r = self.clients["B"].patch(f"/api/projects/{pid}/shots/{sid}",
                                    json={"video_provider": "no-such-endpoint"}, headers=H)
        self.assertEqual(r.status_code, 400)
        # viewer（C）不得 mutate → 403
        r = self.clients["C"].patch(f"/api/projects/{pid}/shots/{sid}",
                                    json={"video_provider": "local-comfy-240"}, headers=H)
        self.assertEqual(r.status_code, 403)

    # ------------------------------------------------------------- hard delete
    def test_hard_delete_removes_project_jobs_media(self):
        tp = self.team_project()
        pid = tp["id"]
        job = {"id": "abcd1234ef02", "kind": "video", "provider": "volcano",
               "project_id": pid, "shot_id": "S01", "task_id": "t-2",
               "state": "queued", "created_at": "2026-11-30 00:00:00",
               "created_by": self.uid["A"]}
        (self._data / "jobs" / f"{job['id']}.json").write_text(json.dumps(job), encoding="utf-8")
        d = self.clients["B"].delete(f"/api/projects/{pid}", headers=H)
        self.assertEqual(d.status_code, 403, "editor 刪 → 403")
        d = self.clients["D"].delete(f"/api/projects/{pid}", headers=H)
        self.assertEqual(d.status_code, 404, "非成員刪 → 404")
        d = self.clients["A"].delete(f"/api/projects/{pid}", headers=H)
        self.assertEqual(d.status_code, 200, "owner 刪 → ✓")
        self.assertFalse((self._data / "projects" / f"{pid}.json").exists(), "專案檔已刪")
        self.assertFalse((self._data / "jobs" / f"{job['id']}.json").exists(), "job 檔一併刪")
        # 刪後 job 一併 404（含對原成員）
        self.assertEqual(self.clients["A"].get(f"/api/jobs/{job['id']}", headers=H).status_code, 404)

    # ------------------------------------------------------------- to-project 目標授權
    def test_to_project_target_authorization(self):
        src = self.team_project()  # 來源在 T1：C（viewer）可 read、D 不可
        sid = self.clients["A"].post(f"/api/projects/{src['id']}/workbench",
                                     json={"title": "s"}, headers=H).get_json()["session"]["id"]
        tp = self.team_project()
        # D（來源非成員）→ 404；C（來源 viewer 可讀、對目標僅 viewer）→ 403
        r = self.clients["D"].post(f"/api/projects/{src['id']}/workbench/{sid}/to-project/preview",
                                   json={"mode": "other", "target_project_id": tp["id"]}, headers=H)
        self.assertEqual(r.status_code, 404, "來源非成員 → 404")
        r = self.clients["C"].post(f"/api/projects/{src['id']}/workbench/{sid}/to-project/preview",
                                   json={"mode": "other", "target_project_id": tp["id"]}, headers=H)
        self.assertEqual(r.status_code, 403, "來源 read ✓＋目標 write ✗（viewer）→ 403")

    # ------------------------------------------------------------- D28 reset-notice
    def test_reset_notice_ack_self_and_version_cas(self):
        m = self.uid["B"]
        inv = self.service.create_invitation(self.a | {"system_role": "owner"}, "n1@example.com", "member")
        self.service.create_reset(self.a | {"system_role": "owner"}, m)
        # B 原本 session 已被撤銷 → 重新登入帶 reset_notice
        c = self.appmod.app.test_client()
        r = c.post("/api/auth/login", json={"email": "b@example.com", "password": PW}, headers=H)
        user = r.get_json()["user"]
        self.assertIn("reset_notice", user, "重設後登入必須帶提示")
        nid = user["reset_notice"]["id"]
        # 未 ack 前重複登入仍帶
        r2 = c.post("/api/auth/login", json={"email": "b@example.com", "password": PW}, headers=H)
        self.assertIn("reset_notice", r2.get_json()["user"])
        # R2 reset 覆寫並撤銷 B 的全部 session（D28 b）→ B 須重新登入
        self.service.create_reset(self.a | {"system_role": "owner"}, m)
        c = self.appmod.app.test_client()
        r3 = c.post("/api/auth/login", json={"email": "b@example.com", "password": PW}, headers=H)
        self.assertEqual(r3.status_code, 200)
        cur_notice = r3.get_json()["user"]["reset_notice"]
        # R1 的延遲 ack（用舊 id）→ 409、不清除 R2
        stale = c.post("/api/auth/reset-notice-ack", json={"id": nid}, headers=H)
        self.assertEqual(stale.status_code, 409, "舊版本 ack → 409 notice_superseded")
        # 他人（A，admin）不可替 B ack → 403；未登入 → 401
        ra = self.clients["A"].post("/api/auth/reset-notice-ack", json={"id": cur_notice["id"]}, headers=H)
        self.assertEqual(ra.status_code, 403, "ack 為 self 動作（D35）：非本人 → 403")
        # 本體 ack → 清除、且不再出現
        ok = c.post("/api/auth/reset-notice-ack", json={"id": cur_notice["id"]}, headers=H)
        self.assertEqual(ok.status_code, 200)
        r4 = c.post("/api/auth/login", json={"email": "b@example.com", "password": PW}, headers=H)
        self.assertNotIn("reset_notice", r4.get_json()["user"])

    # ------------------------------------------------------------- D16a 覆蓋統計
    def test_every_nonpublic_route_has_policy(self):
        """矩陣健全性：REQUIREMENTS 非空、白名單路由數符合 §13（95 條含 static）。"""
        app = self.appmod.app
        rules = list(app.url_map.iter_rules())
        self.assertEqual(len(rules), 153, "路由總數（98＋M1 director 9 條＋schema 1 條＋M2 tokens 3 條＋M2c oauth 11 條＋M3 18 條（含分鏡匯入）＋PUB-01 visibility 1 條＋兌換頁 2 條（/redeem、preview）＋M3-05 discard 1 條＋M4 quota 2 條（quota-clear、settings/quota-codes）＋M4 P1b 7 條（allowances GET/POST/DELETE、preauth status、generation-requests list/approve/reject））")
        policies = set(self.declared.values())
        for need in ("project:read", "project:write", "project:delete", "system:admin", "self"):
            self.assertIn(need, policies)

    # ------------------------------------------------------------- D16c 逐路由矩陣（D46 P2-1）
    # 期望語義（fixture 用 team 專案：A=owner、B=editor、C=viewer、D 非成員）：
    #   "ok"  = 授權通過（狀態碼不得為 403/404；400/422/500 屬 body 合法性，非授權層）
    #   "403" = 是成員但角色不足；"404" = 非成員／資源不可見（D34）
    EXPECT_TEAM = {
        "project:read":   {"D": "404", "C": "ok",  "B": "ok",  "A": "ok"},
        "project:write":  {"D": "404", "C": "403", "B": "ok",  "A": "ok"},
        "project:delete": {"D": "404", "C": "403", "B": "403", "A": "ok"},
        # to-project mode=new（實作編號19）：新專案歸「來源專案的 workspace」→
        # 授權=對來源區 write：B（editor）✓ 放行、C（viewer）403、D 404
        "to-project":     {"D": "404", "C": "403", "B": "ok",  "A": "ok"},
        # /api/voices/clone 是 multipart 上傳、登入者皆可用（D29：clone 本人持有）——
        # 矩陣的 json body 打它必得 400（body 語義），授權層不擋 → 全角色 "ok"
        "voice:clone":    {"D": "ok",  "C": "ok",  "B": "ok",  "A": "ok"},
        "voice:use":      {"D": "404", "C": "403", "B": "ok",  "A": "ok"},
        "voice:list":     {"D": "ok",  "C": "ok",  "B": "ok",  "A": "ok"},
        "project:create": {"D": "ok",  "C": "ok",  "B": "ok",  "A": "ok"},
        "project:list":   {"D": "ok",  "C": "ok",  "B": "ok",  "A": "ok"},
        # M1 Director：team dp fixture（A 建立於 T1 團隊）→ read 非成員 404、viewer ok；
        # write viewer 403、editor ok；delete 僅 owner；create/list 各角色落 personal → 全 ok
        "director:read":   {"D": "404", "C": "ok",  "B": "ok",  "A": "ok"},
        "director:write":  {"D": "404", "C": "403", "B": "ok",  "A": "ok"},
        "director:delete": {"D": "404", "C": "403", "B": "403", "A": "ok"},
        "director:create": {"D": "ok",  "C": "ok",  "B": "ok",  "A": "ok"},
        "director:list":   {"D": "ok",  "C": "ok",  "B": "ok",  "A": "ok"},
        # A = bootstrap owner＝S1 語義的系統管理員（system_role='owner'）→ admin API 對 A 放行
        "system:admin":   {"D": "403", "C": "403", "B": "403", "A": "ok"},
        "account:admin":  {"D": "403", "C": "403", "B": "403", "A": "ok"},
        "self":           {"D": "ok",  "C": "ok",  "B": "ok",  "A": "ok"},
        "page":           {"D": "ok",  "C": "ok",  "B": "ok",  "A": "ok"},
    }
    PUBLIC_RULES = {"/", "/api/auth/login", "/api/auth/register", "/api/auth/redeem", "/api-page"}
    # rule 級特例（policy 之上的建立者/發起者維度）：job cancel 僅發起者可取消（§4）——
    # fixture 的 job 由 A 建立 → B（editor 但非發起者）也 403
    RULE_EXPECT = {
        # M2C-02 P1：from-legacy 讀來源前驗 read——D（非來源工作區成員）改預期 404
        #（修正前「來源 404 卻升級成功」被矩陣誤列為 ok）
        ("/api/director/projects/from-legacy", "POST"):
            {"D": "404", "C": "ok", "B": "ok", "A": "ok"},
        ("/api/projects/<pid>/jobs/<jid>/cancel", "POST"):
            {"D": "404", "C": "403", "B": "403", "A": "ok"},
        # preview 不 mutate（r1 確認）：read(來源) 即可——viewer（C）也放行
        ("/api/projects/<pid>/workbench/<sid>/to-project/preview", "POST"):
            {"D": "404", "C": "ok", "B": "ok", "A": "ok"},
        # M3-r2 M3-01：apply 需 base 相符——B 先套成功（revision 推進）後，
        # A 重套同一 turn 為 revision_conflict 409（重複套用歸 M3-09 追蹤）
        ("/api/director/projects/<dp_id>/conversations/<conv_id>/turns/<turn_id>/apply", "POST"):
            {"D": "404", "C": "403", "B": "ok", "A": "409"},
        # M4 P1b：allowance 頒發／撤銷＝system:admin（2026-12-09 裁示）——B（editor）／C（viewer）／
        # D（本人，非 admin）→ 403 在授權層；A（admin）→ 400（body 缺參數）
        ("/api/settings/allowances", "POST"):
            {"D": "403", "C": "403", "B": "403", "A": "ok"},
    }

    def _fx_pid(self):
        pid = self.team_project()["id"]
        # 每個 rule 的 fx 專案統一補一個 approved 角色：script/expand、導演匯入等
        # 成功分支的前置（400「請先確認角色」不得出現在成功矩陣）
        from reach_video.store import load_project, save_project
        plan = load_project(pid)
        cast = plan.setdefault("cast", [])
        if not any(c.get("id") == "C1" for c in cast):
            cast.append({"id": "C1", "name": "Fx", "description": "matrix fixture cast",
                         "status": "approved"})
            save_project(plan)
        return pid

    def _fx_jid(self, pid):
        jid = "abcd1234ef99"
        (self._data / "jobs" / f"{jid}.json").write_text(json.dumps(
            {"id": jid, "kind": "video", "provider": "volcano", "project_id": pid,
             "shot_id": "S01", "task_id": "t-fx", "state": "queued",
             "created_at": "2026-11-30 00:00:00", "created_by": self.uid["A"]}), encoding="utf-8")
        return jid

    def _fx_node(self, pid, nid="N1"):
        from reach_video.store import load_project, save_project
        plan = load_project(pid)
        nodes = plan.setdefault("canvas", {}).setdefault("nodes", [])
        if not any(n.get("id") == nid for n in nodes):
            # kind="compose"：audio-plan 只認 compose 節點（矩陣 fixture 需過資源語義檢查）
            nodes.append({"id": nid, "kind": "compose", "status": "idle"})
            save_project(plan)
        return nid

    def _fx_cast(self, pid, cid="C1"):
        from reach_video.store import load_project, save_project
        plan = load_project(pid)
        cast = plan.setdefault("cast", [])
        if not any(c.get("id") == cid for c in cast):
            cast.append({"id": cid, "name": "Fx", "description": "matrix fixture cast",
                         "status": "draft"})
            save_project(plan)
        return cid

    def _fx_shot(self, pid, sid="S01"):
        from reach_video.store import load_project, save_project
        plan = load_project(pid)
        shots = plan.setdefault("shots", [])
        if not any(s.get("id") == sid for s in shots):
            shots.append({"id": sid, "beat": "fx", "status": "draft", "title": "Fx Shot"})
            save_project(plan)
        return sid

    def _fx_victim_uid(self):
        """admin API 的 uid fixture：獨立犧牲 user（reset/patch 的目標，不影響矩陣角色）。"""
        if not hasattr(self, "_victim_uid"):
            with self.db.tx() as cur:
                u = self.service._create_user(cur, "victim@example.com", PW, "member", "Victim")
                self._victim_uid = u["id"]
        return self._victim_uid

    def _tokens_create_for_matrix(self, who):
        """M2a：矩陣用 PAT fixture（token_id 參數）。以「該角色的 clients session」建立，
        免繞 service 簽名；每次呼叫建一顆（矩陣逐路由共用同一 fx dict，實際只建一次）。"""
        if not hasattr(self, "_matrix_pat_cache"):
            self._matrix_pat_cache = {}
        uid = self.uid[who]
        if uid not in self._matrix_pat_cache:
            from reach_video.iam import tokens as iam_tokens
            self._matrix_pat_cache[uid] = iam_tokens.create_pat(
                uid, name="matrix-fx", scopes=["director:read"], ttl_days=1)
        return self._matrix_pat_cache[uid]

    def _fx_allowance(self, who):
        """M4 P1b：DELETE /api/settings/allowances/<int:aid> fixture——每角色一筆
        「本人頒發」的 allowance（頒發者本人可撤銷）。"""
        if not hasattr(self, "_fx_allowance_cache"):
            self._fx_allowance_cache = {}
        if who not in self._fx_allowance_cache:
            _, trow = self._tokens_create_for_matrix(who)
            with self.db.tx() as cur:
                cur.execute(
                    "INSERT INTO generation_allowances (token_id, workspace_id, kind, limit_jobs, created_by) "
                    "VALUES (%s, %s, 'image', 5, %s) RETURNING id",
                    (trow["id"], self.team, self.uid[who]))
                self._fx_allowance_cache[who] = cur.fetchone()["id"]
        return self._fx_allowance_cache[who]

    def _fx_gr(self, who, pid):
        """M4 P1b：generation-requests approve/reject fixture——每「角色×專案」一筆 pending 請求。
        （每個 rule 的 fx 專案不同——team_project() 每呼叫建新專案——cache 需含 pid，
        否則 reject rule 拿到別的專案 pid → service 層 project 範圍驗證 404。）"""
        if not hasattr(self, "_fx_gr_cache"):
            self._fx_gr_cache = {}
        key = (who, pid)
        if key not in self._fx_gr_cache:
            rid = f"gr_matrixfx{who.lower()}{abs(hash(key)) % 100000}"
            with self.db.tx() as cur:
                cur.execute(
                    """INSERT INTO generation_requests
                       (request_id, principal, user_id, workspace_id, project_id, kind,
                        provider, model, status, payload_sha256)
                       VALUES (%s, %s, %s, %s, %s, 'image', 'volcano', 'm-fx', 'pending_approval', %s)
                       RETURNING id""",
                    (rid, f"user:{self.uid[who]}", self.uid[who], self.team, pid,
                     f"sha-matrix-{who}"))
                self._fx_gr_cache[key] = rid
        return self._fx_gr_cache[key]

    def _fx_conv(self, pid):
        r = self.clients["A"].post(f"/api/projects/{pid}/director", json={"text": "fx"}, headers=H)
        conv = (r.get_json() or {}).get("conversation") or {}
        cid = conv.get("id")
        self.assertTrue(cid, f"director 對話 fixture 建立失敗：{r.status_code}")
        return cid

    def _fx_wbsid(self, pid):
        r = self.clients["A"].post(f"/api/projects/{pid}/workbench", json={}, headers=H)
        sess = (r.get_json() or {}).get("session") or {}
        sid = sess.get("id")
        self.assertTrue(sid, f"workbench session fixture 建立失敗：{r.status_code}")
        # 矩陣需求：wb 的 shots/<int:index>/image 以 index 取 session 內 shot——
        # 新 session shots 為空 → index 0 必 404；先在 session 內建 1 個 shot
        from reach_video.store import load_project, save_project
        plan = load_project(pid)
        ss = self.appmod._wb(plan)["sessions"][sid]
        ss.setdefault("shots", []).append({"id": "W1", "title": "Fx", "status": "draft"})
        save_project(plan)
        return sid

    def _fx_authsid(self, who):
        r = self.clients[who].get("/api/auth/sessions", headers=H)
        rows = (r.get_json() or {}).get("sessions") or []
        self.assertTrue(rows, "auth session fixture 為空")
        return str(rows[0]["id"])

    def _fx_dp(self):
        """M1 Director team fixture：A 在 T1 團隊建 DirectorProject（授權矩陣用）。"""
        from reach_video.services import authz as _a, director as _d
        p = _a.Principal(user_id=self.uid["A"])
        dp = _d.create_project(p, title="MX-Director", workspace_id=self.team)
        return dp["id"]

    def _fx_dp_rev(self, dp_id):
        from reach_video.services import director as _d
        return _d._load(dp_id)["rev"]

    def _fx_dp_shot(self, dp_id):
        """M1 Director entity fixture：在 team dp 建一個 shot，回傳 shot_id。"""
        from reach_video.services import authz as _a, director as _d
        p = _a.Principal(user_id=self.uid["A"])
        sid = "sh_aaaaaaaaaaaa"
        _d.upsert_entity(p, dp_id, "shots", {"shot_id": sid, "title": "Fx Shot"})
        return sid

    def _dir_shot_rev(self, dp_id, shot_id):
        from reach_video.services import director as _d
        for e in _d._load(dp_id).get("shots") or []:
            if e.get("shot_id") == shot_id:
                return e.get("revision")
        return None

    # ------------------------------------------------- M3 fixture：對話／turn／事實／範本
    def _fx_dconv(self, dp_id):
        """M3：在 V3 DirectorProject 建 conversation（回 conv_id）。"""
        from reach_video.services import authz as _a, director as _d
        p = _a.Principal(user_id=self.uid["A"])
        conv = _d.create_conversation(p, dp_id, title="fx")
        return conv["id"]

    def _fx_dturn(self, dp_id, conv_id):
        """M3：在 V3 conversation 直寫一個 done turn（proposal 帶可套用 shots → apply 可 2xx；
        M3-r1 M3-02 起空 proposal 套用為 422）。"""
        from reach_video.services import director as _d
        with _d.store.document_lock(_d.NS, dp_id):
            dp = _d._load(dp_id)
            conv = dp["conversations"][conv_id]
            tid = _d.new_id("turn")
            now = "2026-01-01T00:00:00+00:00"
            # M3-r2：目標實體必須存在且 base 相符，apply 才能 2xx
            if not any(s.get("shot_id") == "sh_fab0aaaaaaaa" for s in (dp.get("shots") or [])):
                dp.setdefault("shots", []).append(
                    {"shot_id": "sh_fab0aaaaaaaa", "title": "Fx 鏡",
                     "duration_estimate": "5/1", "revision": 0,
                     "provenance": {"origin": "user"}})
            conv.setdefault("turns", {})[tid] = {
                "id": tid, "status": "done", "response_type": "proposal",
                "proposal": {"shots": [{"shot_id": "sh_fab0aaaaaaaa", "title": "Fx 鏡",
                                        "duration_estimate": "5/1"}]},
                "proposal_base": {"script": 0, "visual_bible": 0,
                                  "shots": {"sh_fab0aaaaaaaa": 0}},  # M3-r2：base 必記
                "request": {"text": "fx", "mode": "original", "provider": None,
                            "model": None, "attachment_name": ""},
                "started_at": now, "finished_at": now}
            _d.store.save_document(_d.NS, dp_id, dp)
        return tid

    def _fx_dp_fact(self, dp_id):
        """M3-2e：provenance.kind=fact 的 shot fixture（事實確認用）。"""
        from reach_video.services import authz as _a, director as _d
        p = _a.Principal(user_id=self.uid["A"])
        sid = "sh_facaaaaaaaaaa"
        _d.upsert_entity(p, dp_id, "shots",
                         {"shot_id": sid, "title": "Fx Fact",
                          "provenance": {"kind": "fact", "origin": "user"}})
        return sid

    def _fx_dp_editshot(self, dp_id, shot_id):
        """M3-2d：對 fx shot 補一次編輯 → history 至少一筆快照（diff fixture）。"""
        from reach_video.services import authz as _a, director as _d
        p = _a.Principal(user_id=self.uid["A"])
        _d.upsert_entity(p, dp_id, "shots", {"shot_id": shot_id, "title": "Fx Shot v2"},
                         expected_revision=self._dir_shot_rev(dp_id, shot_id))

    def _fx_diff_reva(self, dp_id, shot_id):
        """M3-2d：取 diff 用的歷史版本號（最舊快照的 revision）。"""
        from reach_video.services import director as _d
        snaps = (_d._load(dp_id).get("history") or {}).get("shots", {}).get(shot_id) or []
        self.assertTrue(snaps, "diff fixture 缺歷史快照")
        return int(snaps[0]["revision"])

    def _fx_tpl(self):
        """M3-2c：team workspace 建 character 範本，回範本 id（int）。"""
        from reach_video.services import authz as _a, wtemplates as _wt
        p = _a.Principal(user_id=self.uid["A"])
        row = _wt.save(p, self.team, "character", "Fx Tpl", {"name": "Fx Character"})
        return int(row["id"])

    def _fx_quota_provider(self):
        """M4 quota（fb45c44）：取第一個有模型的 provider id，並為其首個模型種一筆 quota 紀錄
        （quota-clear 對無紀錄模型回 404——資源語義；清除動作本身冪等可重複）。"""
        from reach_video.config import mark_model, PROVIDERS
        pid = next((p for p, c in PROVIDERS.items() if c.get("models")), None)
        assert pid, "測試環境需至少一個有模型的 provider"
        mid = PROVIDERS[pid]["models"][0]["id"]
        mark_model(pid, mid, "quota", note="matrix fixture")
        return pid

    def _fixture(self, arg, rule, method, who, fx=None):
        fx = fx or {}
        pid = fx.get("pid") or self._fx_pid()  # 同 rule 的參數共用同一份專案 fixture
        if arg == "pid":
            if rule.rule == "/api/providers/<pid>":
                return "prov000001"
            if "quota-clear" in rule.rule:
                # M4 quota（fb45c44）：<pid> 是 provider id，非專案 id；回真 provider 供 mid fixture 使用
                return self._fx_quota_provider()
            return pid
        if arg == "dp_id":
            return self._fx_dp()
        if arg == "entity_type":
            return "shots"
        if arg == "entity_id":
            if "/facts/" in rule.rule:
                return self._fx_dp_fact(fx.get("dp_id"))
            sid = self._fx_dp_shot(fx.get("dp_id"))
            if "/diff/" in rule.rule:
                self._fx_dp_editshot(fx.get("dp_id"), sid)  # 補一次編輯 → 歷史快照
            return sid
        if arg == "jid":
            return self._fx_jid(pid)
        if arg == "token_id":
            # M2a：矩陣角色建「本人」PAT（self 政策：D/C/B revoke 自己的；撤銷語義另測於 M2a 案例）
            _, row = self._tokens_create_for_matrix(who)
            return str(row["id"])
        if arg == "nid":
            return self._fx_node(pid)
        if arg == "cid":
            return self._fx_cast(pid)
        if arg == "conv_id":
            # M3：V3 對話路由的 conv 建在 fx dp 內；legacy 對話維持舊 fixture
            if "/api/director/projects/" in rule.rule:
                return self._fx_dconv(fx.get("dp_id"))
            return self._fx_conv(pid)
        if arg == "turn_id":
            return self._fx_dturn(fx["dp_id"], fx["conv_id"])
        if arg == "wid":
            return self.team
        if arg == "tpl_id":
            return str(self._fx_tpl())  # <int:tpl_id> 路徑代換需字串（re.sub repl）
        if arg == "sid":
            if "workbench" in rule.rule:
                return self._fx_wbsid(pid)
            if "/shots/" in rule.rule:
                return self._fx_shot(pid)
            return self._fx_authsid(who)
        if arg == "slug":
            slugs = self.appmod._doc_slugs() if rule.rule == "/api/docs/<slug>" else None
            return (slugs or ["x"])[0] if rule.rule == "/api/docs/<slug>" else "script"
        if arg == "uid":
            # 犧牲 user：D28 的 reset 會撤銷「目標全部 session」——uid 不可指向矩陣角色，
            # 否則 A reset 自己 → A 被登出、後續路由全 401
            return str(self._fx_victim_uid())
        if arg == "aid":
            # M4 P1b：allowance fixture（每角色一筆本人頒發的，頒發者可撤銷）
            return str(self._fx_allowance(who))
        if arg == "gr_id":
            # M4 P1b：pending 生成請求 fixture（每角色一筆）
            return self._fx_gr(who, pid)
        if arg == "index":
            return "0"
        if arg == "mid":
            # M4 quota（fb45c44）：/api/models/<pid>/<mid>/quota-clear——mid 取 quota provider 首個模型
            #（fixture 先種 quota 紀錄 → clear 回 200；2026-12-09 裁示改 system:admin → 僅 A ok、D/C/B 403）
            pid_real = self._fx_quota_provider()
            from reach_video.config import PROVIDERS
            return PROVIDERS[pid_real]["models"][0]["id"]
        if arg == "name":
            # media 檔案 fixture：在該 rule 的 media 目錄放真檔（send_from_directory 要 is_file）
            if "director" in rule.rule:
                d = self.appmod.DATA / "media" / "director" / fx.get("dp_id")
            else:
                d = self.appmod.DATA / "media" / pid
            d.mkdir(parents=True, exist_ok=True)
            (d / "fx.png").write_bytes(b"\x89PNG\r\n")
            return "fx.png"
        self.fail(f"{method} {rule.rule} 的參數 <{arg}> 缺 fixture（D16c：無測試資料必須失敗）")

    def _body_for(self, rule, method, fx):
        """per-rule 請求 body：矩陣只驗授權層（403/404 分流），body 以「能通過資源語義
        檢查」為原則；未列出的路由給通用 body（400/422 屬 body 合法性，不算授權失敗）。"""
        r = rule.rule
        if r == "/api/projects":
            return {"idea": "雨夜紙鶴", "title": "MX"}
        if r == "/api/projects/<pid>/canvas/run":
            # nid 是 body 參數（不在 rule.arguments）——fixture 節點須在此現建（冪等）
            return {"node_id": self._fx_node(fx.get("pid"))}
        if r == "/api/projects/<pid>/canvas":
            return {"nodes": []}
        if r == "/api/projects/<pid>/director":
            return {"text": "fx"}
        if r == "/api/admin/invitations":
            return {"email": "fx@example.com", "role": "member"}
        if r == "/api/admin/oauth/clients":
            return {"client_id": f"matrix-agent-{os.urandom(4).hex()}", "name": "Matrix",
                    "redirect_uris": ["http://127.0.0.1:1/cb"]}
        if r == "/api/projects/<pid>/characters":
            return {"name": "Fx Character", "description": "matrix fixture character"}
        if r == "/api/projects/<pid>/director/<conv_id>/chat":
            return {"text": "fx"}
        if r.endswith("/workbench/<sid>/chat"):
            return {"text": "fx"}
        if r.endswith("/to-workbench"):
            # handler 會先取對話草稿；fixture conv 無草稿 → 直接給 script 內容
            return {"script": "fx 劇本草稿（矩陣 fixture）"}
        if r.endswith("/to-project") or r.endswith("/to-project/preview"):
            # D36 語義：mode=new 的目標＝請求者 personal（viewer 也要能放行）
            return {"mode": "new"}
        if r == "/api/director/projects":
            return {"title": "MX"}
        if r == "/api/director/projects/<dp_id>":
            return {"title": "MX", "expected_revision": self._fx_dp_rev(fx["dp_id"])}
        if r == "/api/director/projects/<dp_id>/import":
            pkg = {"manifest": {"schema_version": "1.0.0", "title": "MX",
                                "created_at": "2026-12-01T00:00:00Z"},
                   "shots": [{"shot_id": "sh_bbbbbbbbbbbb", "title": "Fx"}]}
            return {"package": pkg, "expected_revision": self._fx_dp_rev(fx["dp_id"])}
        if r == "/api/director/projects/<dp_id>/storyboard-import":
            # SKL-01：最小合法 S3 逐鏡塊 → B/A 走成功分支 2xx（每次新 id，不衝突）
            return {"proposal_text": _SB_FX_TEXT,
                    "expected_revision": self._fx_dp_rev(fx["dp_id"])}
        if r == "/api/director/projects/<dp_id>/entities/<entity_type>/<entity_id>":
            rev = self._dir_shot_rev(fx["dp_id"], fx["entity_id"])
            body = {"title": "MX"}
            if rev is not None:
                body["expected_revision"] = rev
            return body
        if r.endswith("/conversations/<conv_id>/turns"):
            return {"text": "fx"}  # M3-2a：空訊息 422 → 給最小合法 body
        if r.endswith("/facts/<entity_type>/<entity_id>/confirm"):
            return {"expected_revision": self._dir_shot_rev(fx["dp_id"], fx["entity_id"])}
        if r == "/api/workspaces/<wid>/templates":
            # M3-2c：kind/name/payload 齊備（同名即更新，重複掃描不衝突）
            return {"kind": "character", "name": "Fx Tpl", "payload": {"name": "Fx Character"}}
        if r == "/api/templates/<int:tpl_id>/apply":
            return {"dp_id": self._fx_dp()}  # 套用目標 dp（每角色各自新 dp）
        if r == "/api/director/projects/from-legacy":
            pid = self._fx_pid()
            return {"pid": pid, "conv_id": self._fx_conv(pid)}
        return {}

    def _relogin(self, who):
        """矩陣支撐：logout／revoke current session 類路由會把該角色的 session 弄掉，
        繼續掃後續路由前必須重登（D16c）。"""
        email = {"A": "a@example.com", "B": "b@example.com",
                 "C": "c@example.com", "D": "d@example.com"}[who]
        r = self.clients[who].post("/api/auth/login", json={"email": email, "password": PW}, headers=H)
        assert r.status_code == 200, f"矩陣後重登失敗（{who}）：{r.status_code}"

    def _fire(self, rule, method, who):
        c = self.clients[who]
        # D46 除錯：同 (rule, method) 四個角色必須打同一份 fixture（nid 建在 pid 之內）
        # → 每規則只以 A 身分建一次；角色順序 D→C→B→A 讓 delete 類由 A 收尾。
        cache = getattr(self, "_fx_cache", None)
        if cache is None:
            cache = self._fx_cache = {}
        key = (rule.rule, method)
        if method == "DELETE":
            # DELETE 會真刪資源（B 的 write 請求就足以把 fixture 刪掉，A 收尾必 404）
            # → 不共用 cache，四個角色各自現建 fixture（角色順序 D→C→B→A 仍保留）。
            # M2a：fixture 一律以「該角色本人」建（self 政策：非本人的資源走 403/404 語義）
            fx = {}
            for arg in sorted(rule.arguments, key=lambda a: (a not in ("pid", "dp_id"), a)):
                fx[arg] = self._fixture(arg, rule, method, who, fx)
        else:
            if key not in cache:
                fx = {}
                for arg in sorted(rule.arguments, key=lambda a: (a not in ("pid", "dp_id"), a)):  # pid 先行
                    fx[arg] = self._fixture(arg, rule, method, "A", fx)
                cache[key] = fx
            fx = cache[key]
        path = rule.rule
        for arg, val in fx.items():
            # converter 前綴相容：<uid> 與 <int:uid>（字面 replace 對 <int:uid> 失配 → 404）
            path = re.sub(rf"<(?:[^:>]+:)?{re.escape(arg)}>", val, path)
        body = self._body_for(rule, method, cache[key]) if method in ("POST", "PUT", "PATCH") else None
        if rule.rule == "/api/director/projects/<dp_id>/entities/<entity_type>/<entity_id>" \
                and method == "DELETE":
            # F-10 契約：實體 DELETE 需 expected_revision（鎖內比對；缺少 422）
            rev = self._dir_shot_rev(fx["dp_id"], fx["entity_id"])
            body = {"expected_revision": rev} if rev is not None else None
        if rule.rule == "/api/projects/<pid>/uploads" and method == "POST":
            # 上傳是 multipart；json body 必 400「沒有檔案」——改送真檔案（成功分支 2xx）
            r = c.open(path, method=method,
                       data={"files": (io.BytesIO(b"fx-upload-bytes"), "fx.png")},
                       content_type="multipart/form-data", headers=H)
        elif rule.rule.endswith("/diff/<entity_type>/<entity_id>") and method == "GET":
            # M3-2d：diff 需 query rev_a（歷史快照的 revision）——補在 query string
            path = f"{path}?rev_a={self._fx_diff_reva(fx['dp_id'], fx['entity_id'])}"
            r = c.open(path, method=method, json=body, headers=H)
        else:
            r = c.open(path, method=method, json=body, headers=H)
        # PUB-01：回應（尤其 /media/ 的 FileIO）須即時關閉——test_client 不會主動關，
        # 留給 GC 的 finalizer 會被 pytest unraisable 偵測誤計到後續測試（-W error → 失敗）。
        code = r.status_code
        r.close()
        # 破壞性 self 路由：logout／revoke current session → 打完立刻重登，矩陣才能續掃
        if rule.rule == "/api/auth/logout" or (rule.rule == "/api/auth/sessions/<int:sid>" and method == "DELETE"):
            self._relogin(who)
        return code

    def test_matrix_hits_every_route_for_every_role(self):
        """D16c／D46 P2-1（Codex r1）：從 app.url_map 逐路由、依 REQUIREMENTS 政策對
        A/B/C/D 實打 test client；無政策宣告 → fail；缺 fixture → fail。"""
        appmod = self.appmod
        for rule in sorted(appmod.app.url_map.iter_rules(), key=lambda r: r.rule):
            # 白名單與 verify_route_declarations 同構（D16a）：EXACT_PUBLIC／PREFIX_PUBLIC 放行
            if (rule.endpoint == "static"
                    or rule.rule in appmod.ws.EXACT_PUBLIC
                    or any(rule.rule.startswith(p) for p in appmod.ws.PREFIX_PUBLIC)):
                continue
            for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
                policy = appmod.ws.REQUIREMENTS.get((rule.rule, method))
                self.assertIsNotNone(policy, f"{method} {rule.rule} 缺 @requires 宣告（D16a）")
                expect = self.RULE_EXPECT.get((rule.rule, method)) or self.EXPECT_TEAM.get(policy)
                self.assertIsNotNone(expect, f"{method} {rule.rule} 政策 {policy} 無期望矩陣")
                for who in ("D", "C", "B", "A"):  # 先打權限小者；delete 類由 A 收尾
                    status = self._fire(rule, method, who)
                    want = expect[who]
                    if want == "404":
                        self.assertEqual(status, 404, f"{who} {method} {rule.rule}（{policy}）應 404，得 {status}")
                    elif want == "403":
                        self.assertEqual(status, 403, f"{who} {method} {rule.rule}（{policy}）應 403，得 {status}")
                    elif want == "409":
                        self.assertEqual(status, 409, f"{who} {method} {rule.rule}（{policy}）應 409，得 {status}")
                    elif method == "GET":
                        # D48 P2-①：GET 成功分支嚴格 2xx（Provider/ComfyUI 已 mock）
                        self.assertTrue(200 <= status < 300,
                                        f"{who} {method} {rule.rule}（{policy}）GET 應 2xx，得 {status}")
                    elif status == 400:
                        reason = ALLOW_400.get((rule.rule, method))
                        self.assertTrue(reason,
                                        f"{who} {method} {rule.rule}（{policy}）400 不在 ALLOW_400 白名單")
                    else:
                        # 非 GET：2xx 通過；401/403/404/4xx/5xx 一律失敗
                        self.assertTrue(200 <= status < 300,
                                        f"{who} {method} {rule.rule}（{policy}）應 2xx，得 {status}")


    def test_viewer_job_get_leaves_data_untouched(self):
        """D48 P2-②：viewer GET /api/jobs/<jid>——REACH_DATA_DIR 下所有檔案的
        mtime 與 hash 完全不變（raw 預檢不觸發 _migrate_plan 落盤）。"""
        import hashlib

        def _snapshot():
            out = {}
            for p in sorted(Path(self._data).rglob("*")):
                if p.is_file():
                    st = p.stat()
                    out[str(p.relative_to(self._data))] = (
                        st.st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
            return out

        pid = self._fx_pid()
        jid = self._fx_jid(pid)
        before = _snapshot()
        r = self.clients["C"].get(f"/api/jobs/{jid}", headers=H)  # C=viewer
        self.assertEqual(r.status_code, 200)
        self.assertEqual(_snapshot(), before,
                         "viewer 的 GET 不得更動 REACH_DATA_DIR 任何檔案（mtime/hash）")

    def test_matrix_fails_on_authz_regression(self):
        """D48 自我測試：故意讓 handler 回 401／500，逐路由矩陣必須失敗——
        防止矩陣自身鈍化（把授權失敗當成功）。"""
        for broken_status in (401, 500):
            with self.subTest(broken=broken_status):
                def _broken():
                    return self.appmod.jsonify(error="matrix self-test"), broken_status
                with mock.patch.dict(self.appmod.app.view_functions,
                                     {"api_projects": _broken}):
                    with self.assertRaises(AssertionError):
                        self.test_matrix_hits_every_route_for_every_role()


if __name__ == "__main__":
    unittest.main()
