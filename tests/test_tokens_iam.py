"""M2a 驗收測試（feat m2-remote-mcp；MCP_SERVER.md §4.2/§4.4、社長規格）。

涵蓋：PAT resolve（過期／撤銷／錯 audience／停用／改密碼）、gate Bearer 優先（Cookie+Bearer
同時只以 Bearer）、scope 宣告（缺宣告 403、不足 403）、allowlist 交集（限縮 A→B 404 含列表）、
PAT_ENABLED=false（建立被拒＋驗證失敗）、稽核無明文、頁面拒 Bearer。
環境：隔離 PG（TEST_DATABASE_URL）；不啟真 server、不碰 35350。
"""
import json
import os
import unittest
from pathlib import Path
from unittest import mock

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
H = {"X-Requested-With": "fetch"}
PW = "correct-horse-battery"


def _tmp_data():
    import tempfile

    d = Path(tempfile.mkdtemp(prefix="reach-tokens-"))
    for sub in ("projects", "jobs", "media", "director"):
        (d / sub).mkdir()
    return d


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class TokensIamTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._data = _tmp_data()
        cls._env = mock.patch.dict(os.environ, {
            "DATABASE_URL": TEST_URL, "APP_ENV": "production",
            "REACH_DATA_DIR": str(cls._data), "PAT_ENABLED": "true",
        })
        cls._env.start()
        from reach_video.iam import db
        import app as appmod
        from reach_video import config, store, voices

        cls.db = db
        cls.appmod = appmod
        cls.service = __import__("reach_video.iam.service", fromlist=["x"])
        cls.tokens = __import__("reach_video.iam.tokens", fromlist=["x"])
        cls.wsmod = __import__("reach_video.workspace", fromlist=["x"])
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
        db.migrate()
        appmod.ws.verify_route_declarations(appmod.app)

    @classmethod
    def tearDownClass(cls):
        cls._store_paths.stop()
        cls._voice_paths.stop()
        cls._paths.stop()
        cls._env.stop()

    def setUp(self):
        with self.db.tx() as cur:
            cur.execute("TRUNCATE users, invitations, audit_logs, access_tokens RESTART IDENTITY CASCADE")
        for sub in ("projects", "jobs"):
            for p in (self._data / sub).glob("*.json"):
                p.unlink()
        self.http = self.appmod.iam_http
        self.http._attempts.clear()
        self.c = self.appmod.app.test_client()
        self.a = self.service.bootstrap_owner("a@example.com", PW)
        inv = self.service.create_invitation(self.a | {"system_role": "owner"}, "b@example.com", "member")
        self.b = self.service.redeem(inv["token"], PW)
        # B 登入（登入即保證 personal workspace）
        self.cb = self.appmod.app.test_client()
        r = self.cb.post("/api/auth/login", json={"email": "b@example.com", "password": PW}, headers=H)
        assert r.status_code == 200, r.get_json()
        with self.db.tx() as cur:
            cur.execute(
                "SELECT w.id FROM workspaces w JOIN workspace_members m ON m.workspace_id=w.id "
                "WHERE m.user_id=%s AND w.type='personal'", (self.b["id"],))
            self.b_personal = cur.fetchone()["id"]

    def _pat(self, scopes=("director:read",), workspace_ids=None, audience=None, user=None, ttl_days=30):
        u = user or self.b
        kw = {} if audience is None else {"audience": audience}
        plaintext, row = self.tokens.create_pat(
            u["id"], name="t", scopes=list(scopes), workspace_ids=workspace_ids,
            ttl_days=ttl_days, **kw)
        return plaintext, row

    # ---- resolve 基本與失效路徑 ----
    def test_resolve_happy_and_failures(self):
        plaintext, _ = self._pat()
        hit = self.tokens.resolve(plaintext, audience="reach:api")
        self.assertIsNotNone(hit)
        self.assertEqual(hit["user"]["id"], self.b["id"])
        # 錯 token → None
        self.assertIsNone(self.tokens.resolve("wrong-token", audience=""))
        # 錯 audience（token 有 audience 值時）→ 401 來源：resolve 回 None
        p2, _ = self._pat(audience="reach:mcp")
        self.assertIsNone(self.tokens.resolve(p2, audience="reach:api"))
        self.assertIsNotNone(self.tokens.resolve(p2, audience="reach:mcp"))
        # 撤銷 → 立即失效
        rows = self.tokens.list_for_user(self.b["id"])
        self.tokens.revoke(rows[0]["id"], self.b)
        self.assertIsNone(self.tokens.resolve(plaintext, audience="reach:api"))

    def test_expired_token_fails(self):
        plaintext, _ = self._pat(ttl_days=1)
        with self.db.tx() as cur:
            cur.execute("UPDATE access_tokens SET expires_at = now() - interval '1 minute'")
        self.assertIsNone(self.tokens.resolve(plaintext, audience="reach:api"))

    # ---- r1 P2：audience 嚴格驗證（任一為空即拒；僅 reach:api／reach:mcp）----
    def test_audience_enforced_strict(self):
        plaintext, _ = self._pat()  # 預設 audience=reach:api
        self.assertIsNotNone(self.tokens.resolve(plaintext, audience="reach:api"))
        self.assertIsNone(self.tokens.resolve(plaintext, audience=""))  # 要求空 → 拒
        self.assertIsNone(self.tokens.resolve(plaintext, audience="reach:mcp"))  # 不符 → 拒
        with self.db.tx() as cur:
            cur.execute("UPDATE access_tokens SET audience=''")  # 舊資料 audience 空 → 拒
        self.assertIsNone(self.tokens.resolve(plaintext, audience="reach:api"))

    def test_create_pat_rejects_unknown_audience(self):
        with self.assertRaises(self.service.IamError) as cm:
            self.tokens.create_pat(self.b["id"], name="t", scopes=["director:read"], audience="bogus")
        self.assertEqual(cm.exception.status, 422)

    # ---- gate：Bearer 路徑 ----
    def test_gate_bearer_on_director_and_missing_scope(self):
        plaintext, _ = self._pat(scopes=("director:read",))
        r = self.c.get("/api/director/projects", headers={**H, "Authorization": f"Bearer {plaintext}"})
        self.assertEqual(r.status_code, 200, r.get_json())
        # scope 不足：write 路由用 read token → 403
        r = self.c.post("/api/director/projects", json={"title": "X"},
                        headers={**H, "Authorization": f"Bearer {plaintext}"})
        self.assertEqual(r.status_code, 403)
        # 缺宣告：/api/voices 未宣告 token_scopes → Bearer 一律 403
        plaintext_w, _ = self._pat(scopes=("director:read", "job:read"))
        r = self.c.get("/api/voices", headers={**H, "Authorization": f"Bearer {plaintext_w}"})
        self.assertEqual(r.status_code, 403)

    def test_gate_rejects_bad_tokens(self):
        for tok in ("", "Bearer ", "Bearer wrong", "Bearer " + "x" * 40):
            r = self.c.get("/api/director/projects", headers={**H, "Authorization": tok})
            self.assertEqual(r.status_code, 401, tok)
        # Cookie+Bearer 同時：只以 Bearer 判定（壞 Bearer → 401，即使 cookie 有效）
        r = self.cb.get("/api/director/projects",
                        headers={**H, "Authorization": "Bearer wrong"})
        self.assertEqual(r.status_code, 401)

    def test_bearer_on_page_rejected(self):
        plaintext, _ = self._pat()
        r = self.c.get("/login", headers={**H, "Authorization": f"Bearer {plaintext}"})
        self.assertEqual(r.status_code, 403)

    # ---- allowlist 交集（MCP_SERVER.md §5.1）----
    # ---- 社長裁定 r1-1：director:read 不得列出一般專案；project:read 才能 ----
    def test_project_read_scope_separates_lists(self):
        p_dir, _ = self._pat(scopes=("director:read",))
        r = self.c.get("/api/projects", headers={**H, "Authorization": f"Bearer {p_dir}"})
        self.assertEqual(r.status_code, 403)
        p_proj, _ = self._pat(scopes=("project:read",))
        r = self.c.get("/api/projects", headers={**H, "Authorization": f"Bearer {p_proj}"})
        self.assertEqual(r.status_code, 200, r.get_json())

    # ---- r1 P1：清單型 API 也以 allowlist 交集過濾（MCP_SERVER.md §5.1）----
    def test_projects_list_honors_allowlist(self):
        # 同使用者屬 personal＋shared 兩 workspace；PAT 只允 shared → 列表只含 shared；
        # ?workspace_id=<personal> → 404（不得回 B 的資料）
        shared = "w_a1b2c3d4e5"
        with self.db.tx() as cur:
            cur.execute(
                "INSERT INTO workspaces (id,name,type,created_by) VALUES (%s,'Shared FX','team',%s) "
                "ON CONFLICT (id) DO NOTHING", (shared, self.b["id"]))
            cur.execute(
                "INSERT INTO workspace_members (workspace_id,user_id,role) VALUES (%s,%s,'owner') "
                "ON CONFLICT DO NOTHING", (shared, self.b["id"]))
        pt, _ = self._pat(scopes=("project:read",), workspace_ids=[shared])
        r = self.cb.post("/api/projects", json={"title": "屬 personal", "idea": "fx"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        r = self.cb.post("/api/projects", json={"title": "屬 shared", "idea": "fx", "workspace_id": shared}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        # session（未限縮）兩個都看得到
        r = self.cb.get("/api/projects", headers=H)
        titles = {p["title"] for p in r.get_json()["projects"]}
        self.assertEqual(titles, {"屬 personal", "屬 shared"})
        # PAT（限縮 shared）只看得到 shared
        r = self.c.get("/api/projects", headers={**H, "Authorization": f"Bearer {pt}"})
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual([p["title"] for p in r.get_json()["projects"]], ["屬 shared"])
        # 指定 personal → 404（不在 allowlist）
        r = self.c.get(f"/api/projects?workspace_id={self.b_personal}",
                       headers={**H, "Authorization": f"Bearer {pt}"})
        self.assertEqual(r.status_code, 404)

    def test_projects_list_public_also_allowlisted(self):
        # r1 P1：public 過濾不得繞過 workspace_allowlist（與單筆讀取同語意——
        # allowlist 外的 public 專案：列表不列、單筆 404）
        shared = "w_a1b2c3d4e5"
        with self.db.tx() as cur:
            cur.execute(
                "INSERT INTO workspaces (id,name,type,created_by) VALUES (%s,'Shared FX','team',%s) "
                "ON CONFLICT (id) DO NOTHING", (shared, self.b["id"]))
            cur.execute(
                "INSERT INTO workspace_members (workspace_id,user_id,role) VALUES (%s,%s,'owner') "
                "ON CONFLICT DO NOTHING", (shared, self.b["id"]))
        pt, _ = self._pat(scopes=("project:read",), workspace_ids=[shared])
        r = self.cb.post("/api/projects", json={"title": "personal 公開", "idea": "fx"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        pub_pid = r.get_json()["plan"]["id"]
        # B 對自己 personal 有 write → 切 public（讓 public 過濾與 allowlist 交叉）
        r = self.cb.put(f"/api/projects/{pub_pid}/visibility", json={"visibility": "public"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        r = self.cb.post("/api/projects", json={"title": "屬 shared", "idea": "fx", "workspace_id": shared}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        # PAT（限縮 shared）：allowlist 外的 public 專案不得出現在列表
        r = self.c.get("/api/projects", headers={**H, "Authorization": f"Bearer {pt}"})
        self.assertEqual(r.status_code, 200, r.get_json())
        titles = [p["title"] for p in r.get_json()["projects"]]
        self.assertNotIn("personal 公開", titles, "allowlist 外的 public 專案不得列入")
        self.assertIn("屬 shared", titles)
        # 單筆同語意（現行）：該路由未宣告 token_scopes → M2-3 scope gate 403 先於
        # allowlist 404（allowlist 的「404 同非成員」適用於有宣告的路由，
        # 見 test_allowlist_workspace_isolation）
        r = self.c.get(f"/api/projects/{pub_pid}", headers={**H, "Authorization": f"Bearer {pt}"})
        self.assertEqual(r.status_code, 403)
        # session（未限縮）不受影響，仍看得到自己的 public 專案
        r = self.cb.get("/api/projects", headers=H)
        self.assertIn("personal 公開", [p["title"] for p in r.get_json()["projects"]])

    def test_allowlist_workspace_isolation(self):
        # B 的 token 只允許自己的 personal（A1）；建一個 B 可見的第二工作區情境：
        # 對 b_personal 有成員資格 → 200；對任何其他 wid（allowlist 沒有）→ 404。
        plaintext, _ = self._pat(workspace_ids=[self.b_personal])
        # 建立 Director 專案需要 director:write——先測 read 的列表過濾
        p_write, _ = self._pat(scopes=("director:write",), workspace_ids=[self.b_personal])
        r = self.c.post("/api/director/projects", json={"title": "B 專案"},
                        headers={**H, "Authorization": f"Bearer {p_write}"})
        self.assertEqual(r.status_code, 200, r.get_json())
        dp_id = r.get_json()["project"]["id"]
        # 列表：本人 token 只看到自己 allowlist 內的
        r = self.c.get("/api/director/projects", headers={**H, "Authorization": f"Bearer {plaintext}"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual([p["id"] for p in r.get_json()["projects"]], [dp_id])
        # 對 B 的 allowlist 之外（用 a 的專案）：404 同非成員
        ca = self.appmod.app.test_client()
        r = ca.post("/api/auth/login", json={"email": "a@example.com", "password": PW}, headers=H)
        self.assertEqual(r.status_code, 200)
        p_wa, _ = self._pat(user=self.a, scopes=("director:write",))
        r = ca.post("/api/director/projects", json={"title": "A 專案"},
                    headers={**H, "Authorization": f"Bearer {p_wa}"})
        self.assertEqual(r.status_code, 200, r.get_json())
        a_dp = r.get_json()["project"]
        a_wid = a_dp["workspace_id"]
        # B 的 token（allowlist=b_personal）讀 A 的專案 → 404
        r = self.c.get(f"/api/director/projects/{a_dp['id']}",
                       headers={**H, "Authorization": f"Bearer {plaintext}"})
        self.assertEqual(r.status_code, 404)

    # ---- 撤銷時機 ----
    def test_disable_user_revokes_tokens(self):
        plaintext, _ = self._pat()
        with self.db.tx() as cur:
            cur.execute("SELECT * FROM users WHERE id=%s", (self.b["id"],))
            target = cur.fetchone()
        self.service.update_user(self.a | {"system_role": "owner"}, self.b["id"], "disabled", None, None)
        self.assertIsNone(self.tokens.resolve(plaintext, audience="reach:api"))

    def test_change_password_revokes_tokens(self):
        plaintext, _ = self._pat()
        self.service.change_password(self.b, PW, "correct-horse-battery-v2", None)
        self.assertIsNone(self.tokens.resolve(plaintext, audience="reach:api"))

    # ---- PAT_ENABLED=false ----
    def test_pat_disabled(self):
        with mock.patch.dict(os.environ, {"PAT_ENABLED": "false"}):
            with self.assertRaises(Exception):
                self.tokens.create_pat(self.b["id"], name="t", scopes=["director:read"])
        # 既有 token 也驗證失敗（gate 401）
        plaintext, _ = self._pat()
        with mock.patch.dict(os.environ, {"PAT_ENABLED": "false"}):
            r = self.c.get("/api/director/projects", headers={**H, "Authorization": f"Bearer {plaintext}"})
            self.assertEqual(r.status_code, 401)

    # ---- 稽核無明文 ----
    def test_audit_has_no_plaintext(self):
        plaintext, _ = self._pat()
        rows = self.tokens.list_for_user(self.b["id"])
        self.tokens.revoke(rows[0]["id"], self.b)
        with self.db.tx() as cur:
            cur.execute("SELECT detail FROM audit_logs WHERE action LIKE 'token.%'")
            blob = json.dumps([r["detail"] for r in cur.fetchall()], ensure_ascii=False)
        self.assertNotIn(plaintext, blob)

    # ---- r1 P3：建立 PAT 的輸入驗證 ----
    def test_create_pat_rejects_unknown_scope(self):
        with self.assertRaises(self.service.IamError) as cm:
            self.tokens.create_pat(self.b["id"], name="t", scopes=["bogus:read"])
        self.assertEqual(cm.exception.status, 422)
        # 未存入未知字串
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM access_tokens WHERE scopes && %s", (["bogus:read"],))
            self.assertEqual(cur.fetchone()["n"], 0)

    def test_create_pat_rejects_nonmember_workspace(self):
        with self.db.tx() as cur:
            cur.execute(
                "SELECT w.id FROM workspaces w JOIN workspace_members m ON m.workspace_id=w.id "
                "WHERE m.user_id=%s AND w.type='personal'", (self.a["id"],))
            a_personal = cur.fetchone()["id"]
        with self.assertRaises(self.service.IamError) as cm:
            self.tokens.create_pat(self.b["id"], name="t", scopes=["project:read"], workspace_ids=[a_personal])
        self.assertEqual(cm.exception.status, 422)

    # ---- 管理端點（M2-6）----
    def test_token_management_endpoints(self):
        r = self.cb.post("/api/auth/tokens", json={"name": "cli", "scopes": ["director:read"]}, headers=H)
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertIn("token", r.get_json())
        r = self.cb.get("/api/auth/tokens", headers=H)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.get_json()["tokens"]), 1)
        tid = r.get_json()["tokens"][0]["id"]
        r = self.cb.delete(f"/api/auth/tokens/{tid}", headers=H)
        self.assertEqual(r.status_code, 200)
        r = self.cb.get("/api/auth/tokens", headers=H)
        self.assertTrue(r.get_json()["tokens"][0]["revoked_at"])

    # ---- r2 findings（codex m2a 審查）----
    def test_r2_auth01_bearer_scheme_case_insensitive(self):
        """AUTH-01：scheme 大小寫不敏感；認得 Bearer 後驗證失敗一律 401，不回退 Cookie。"""
        pt, _ = self._pat()
        # 小寫 scheme + 有效 token → 200
        r = self.c.get("/api/director/projects", headers={**H, "Authorization": f"bearer {pt}"})
        self.assertEqual(r.status_code, 200, r.get_json())
        # 壞 token／空 token：即使有效 Cookie 也不回退
        for hdr in ("bearer wrong", "BEARER wrong", "Bearer", "Bearer   "):
            r = self.cb.get("/api/director/projects", headers={**H, "Authorization": hdr})
            self.assertEqual(r.status_code, 401, hdr)

    def test_r2_auth04_admin_reset_revokes_pat(self):
        """AUTH-04：管理員發起密碼重設 → 同交易撤銷目標全部 PAT。"""
        pt, _ = self._pat()
        self.service.create_reset(self.a | {"system_role": "owner"}, self.b["id"])
        self.assertIsNone(self.tokens.resolve(pt, audience="reach:api"))

    def _seed_job(self, pid: str) -> None:
        (self._data / "jobs" / "job_r2a05.json").write_text(json.dumps({
            "job_id": "job_r2a05", "project_id": pid, "status": "queued",
            "prompt": "機密提示詞", "kind": "t2v"}), encoding="utf-8")

    def test_r2_auth05_projects_list_jobs_scoped(self):
        """AUTH-05：/api/projects 的 jobs 須另外要求 job:read（PAT scope 限縮）。"""
        r = self.cb.post("/api/projects", json={"title": "R2A05", "idea": "fx"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        pid = r.get_json()["plan"]["id"]
        self._seed_job(pid)
        # session：jobs 照舊回
        r = self.cb.get("/api/projects", headers=H)
        self.assertEqual([j["job_id"] for j in r.get_json()["jobs"]], ["job_r2a05"])
        # PAT 只有 project:read → jobs 不外流
        p1, _ = self._pat(scopes=("project:read",))
        r = self.c.get("/api/projects", headers={**H, "Authorization": f"Bearer {p1}"})
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(r.get_json()["jobs"], [])
        # 加 job:read → 回
        p2, _ = self._pat(scopes=("project:read", "job:read"))
        r = self.c.get("/api/projects", headers={**H, "Authorization": f"Bearer {p2}"})
        self.assertEqual([j["job_id"] for j in r.get_json()["jobs"]], ["job_r2a05"])

    def test_r2_auth06_self_revoke_strict(self):
        """AUTH-06：self 撤銷端點嚴格限本人；admin 不得經此端點撤他人 token。"""
        pt, row = self._pat(user=self.a)
        inv = self.service.create_invitation(self.a | {"system_role": "owner"}, "c@example.com", "admin")
        self.service.redeem(inv["token"], PW)
        cc = self.appmod.app.test_client()
        r = cc.post("/api/auth/login", json={"email": "c@example.com", "password": PW}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        # admin C 經 self 端點撤 A 的 token → 拒（且 token 未被撤銷）
        r = cc.delete(f"/api/auth/tokens/{row['id']}", headers=H)
        self.assertIn(r.status_code, (403, 404), r.get_json())
        self.assertIsNotNone(self.tokens.resolve(pt, audience="reach:api"))
        # 本人撤自己的（回歸）
        pt2, row2 = self._pat()
        r = self.cb.delete(f"/api/auth/tokens/{row2['id']}", headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertIsNone(self.tokens.resolve(pt2, audience="reach:api"))

    def test_r2_auth07_create_with_mcp_audience(self):
        """AUTH-07：公開建立流程可指定 audience（白名單驗證），未知值 422。"""
        r = self.cb.post("/api/auth/tokens",
                         json={"name": "m2", "scopes": ["director:read"], "audience": "reach:mcp"},
                         headers=H)
        self.assertEqual(r.status_code, 201, r.get_json())
        plaintext = r.get_json()["token"]
        self.assertIsNotNone(self.tokens.resolve(plaintext, audience="reach:mcp"))
        self.assertIsNone(self.tokens.resolve(plaintext, audience="reach:api"))
        r2 = self.cb.post("/api/auth/tokens",
                          json={"name": "m3", "scopes": ["director:read"], "audience": "bogus"},
                          headers=H)
        self.assertEqual(r2.status_code, 422, r2.get_json())
        # r2 AUTH-09：明確傳入空值／非字串 → 422（不得靜默轉為預設 reach:api）
        for bad in ("", False, 0, [], {}):
            r3 = self.cb.post("/api/auth/tokens",
                              json={"name": "m4", "scopes": ["director:read"], "audience": bad},
                              headers=H)
            self.assertEqual(r3.status_code, 422, bad)

    def test_r2_auth08_cli_management_uses_session_only(self):
        """AUTH-08：CLI token 管理（login＋後續請求）全程不帶 Bearer；結束後恢復。"""
        from reach_cli.commands import token as tok_cmd

        class FakeClient:
            def __init__(self):
                self._token = "legacy-bearer"
                self.calls = []

            def post(self, path, body=None):
                self.calls.append(("POST", path, self._token))
                return {"ok": True}

            def get(self, path):
                self.calls.append(("GET", path, self._token))
                return {"tokens": []}

        fc = FakeClient()
        with mock.patch.dict(os.environ, {"REACH_EMAIL": "b@example.com", "REACH_PASSWORD": PW}):
            tok_cmd.listing(fc, None)
        self.assertEqual([c[2] for c in fc.calls], ["", ""])  # login 與 list 皆無 Bearer
        self.assertEqual(fc._token, "legacy-bearer")  # 結束後恢復
