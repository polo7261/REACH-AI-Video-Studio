"""IAM Phase 1 測試：需要 Postgres（TEST_DATABASE_URL，預設指向 Docker 的 reach_iam_test）。"""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
H = {"X-Requested-With": "fetch"}
PW = "correct-horse-battery"


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class IamTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": TEST_URL, "APP_ENV": "production"})
        cls.env.start()
        from reach_video.iam import db, http
        import app as appmod

        cls.db, cls.http, cls.service = db, http, __import__("reach_video.iam.service", fromlist=["x"])
        db.migrate()
        cls.client_factory = appmod.app.test_client

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def setUp(self):
        with self.db.tx() as cur:
            cur.execute("TRUNCATE users, invitations, audit_logs RESTART IDENTITY CASCADE")
        self.http._attempts.clear()
        self.c = self.client_factory()
        self.owner = self.service.bootstrap_owner("Boss@Example.com", PW)

    def login(self, client, email="boss@example.com", pw=PW):
        return client.post("/api/auth/login", json={"email": email, "password": pw}, headers=H)

    def member(self, email="m@example.com"):
        inv = self.service.create_invitation(self.owner | {"system_role": "owner"}, email, "member")
        self.service.redeem(inv["token"], PW, "M")
        c = self.client_factory()
        self.assertEqual(self.login(c, email).status_code, 200)
        return c

    def _vis_fixtures(self, client):
        """r1 P3：補一組 public＋private 專案——匿名列表的 all(...) 斷言不得因
        空列表恆真；private 一併驗證「不列入」。"""
        pub = client.post("/api/projects", json={"idea": "fx", "title": "IAM-pub"}, headers=H)
        assert pub.status_code == 200, pub.get_json()
        pub_pid = pub.get_json()["plan"]["id"]
        self.assertEqual(client.put(f"/api/projects/{pub_pid}/visibility",
                                    json={"visibility": "public"}, headers=H).status_code, 200)
        priv = client.post("/api/projects", json={"idea": "fx", "title": "IAM-priv"}, headers=H)
        assert priv.status_code == 200, priv.get_json()
        priv_pid = priv.get_json()["plan"]["id"]
        self.addCleanup(client.delete, f"/api/projects/{pub_pid}", headers=H)
        self.addCleanup(client.delete, f"/api/projects/{priv_pid}", headers=H)
        return pub_pid, priv_pid

    # --- gate
    def test_anonymous_api_and_page_denied(self):
        # PUB-01：匿名列表放行（唯讀，僅 public 專案、無角色欄位值）；寫入仍 401
        pub_pid, priv_pid = self._vis_fixtures(self.member())  # r1 P3：列表非空才有意義
        r = self.c.get("/api/projects")
        self.assertEqual(r.status_code, 200)
        projects = r.get_json()["projects"]
        self.assertTrue(projects, "匿名列表應含 public fixture（all(...) 不得空列表恆真）")
        self.assertIn(pub_pid, [p["id"] for p in projects])
        self.assertNotIn(priv_pid, [p["id"] for p in projects], "private 專案不得列入")
        self.assertTrue(all(p["visibility"] == "public" and p.get("role") is None
                            for p in projects),
                        "匿名列表只應含 public 專案且 role=None")
        self.assertEqual(self.c.post("/api/projects", json={"idea": "x"}, headers=H).status_code, 401)
        r = self.c.get("/studio")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login", r.headers["Location"])
        self.assertEqual(self.c.get("/login").status_code, 200)

    def test_no_database_in_production_is_503_not_open(self):
        with mock.patch.dict(os.environ, {"DATABASE_URL": ""}):
            self.assertEqual(self.client_factory().get("/api/projects").status_code, 503)

    def test_dev_anonymous_only_without_db(self):
        with mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"}):
            self.assertNotEqual(self.client_factory().get("/api/config").status_code, 503)

    def test_adopt_bind_require_login(self):
        """F08：Adopt／Bind 需登入身份（專案 ACL 未完成不能免除登入）。"""
        adopt = "/api/projects/aaaaaaaaaa/canvas/N1/adopt"
        bind = "/api/projects/aaaaaaaaaa/canvas/N1/bind"
        # 匿名：gate 直接 401，不進 handler
        for path in (adopt, bind):
            r = self.c.post(path, json={}, headers=H)
            self.assertEqual(r.status_code, 401, path)
        # 登入後：已過 gate（不再 401；此處因專案不存在回 404）
        self.login(self.c)
        for path in (adopt, bind):
            self.assertNotEqual(self.c.post(path, json={}, headers=H).status_code, 401, path)

    def test_media_requires_login(self):
        """S1-01／S1-F4：/media/* 僅登入者可讀；登入後必須真的進 handler 取到檔案。

        舊斷言用「登入後 404」當證據，但「路由不存在」同樣回 404，無法證明有過 gate、進 handler。
        現以暫存目錄放一個真檔案：登入後必須 200 且 body 與寫入 bytes 完全相等。"""
        import app as appmod
        payload = b"reach-s1-media-payload-\x00\xff"
        with tempfile.TemporaryDirectory() as tmp:
            media_dir = Path(tmp) / "media" / "aaaaaaaaaa"
            media_dir.mkdir(parents=True)
            (media_dir / "x.txt").write_bytes(payload)
            projects = Path(tmp) / "projects"
            projects.mkdir()
            # S2 語義：/media/<pid>/* 需專案存在且標記 workspace_id（§9 migration 補標後無未標記專案；
            # 未標記 → fail-closed 404）。此處標記為登入者（owner）的 personal workspace。
            with self.db.tx() as cur:
                cur.execute(
                    "SELECT w.id FROM workspaces w JOIN workspace_members m ON m.workspace_id=w.id "
                    "WHERE m.user_id=%s AND w.type='personal'", (self.owner["id"],))
                ws_id = cur.fetchone()["id"]
            (projects / "aaaaaaaaaa.json").write_text(
                json.dumps({"id": "aaaaaaaaaa", "workspace_id": ws_id}), encoding="utf-8")
            # r1 P2：媒體路由驗證走 store.media_dir（store.MEDIA 綁定）——與
            # test_pub01/test_tokens 同手法一併 patch，僅 patch appmod.DATA 不再足夠
            from reach_video import store as _store
            with mock.patch.object(appmod, "DATA", Path(tmp)), \
                    mock.patch.object(_store, "MEDIA", Path(tmp) / "media"):
                # PUB-01：匿名 /media/<pid>/<name> 進 gate 唯讀放行，但專案 private
                # → 404（不洩漏存在、不導 /login；與 handler 404 語義一致）
                r = self.c.get("/media/aaaaaaaaaa/x.txt")
                self.assertEqual(r.status_code, 404)
                self.login(self.c)
                got = self.c.get("/media/aaaaaaaaaa/x.txt")
                try:
                    self.assertEqual(got.status_code, 200)
                    self.assertEqual(got.get_data(), payload)
                finally:
                    got.close()  # send_from_directory 的檔案句柄需關閉，否則 ResourceWarning
                # 登入後但檔案不存在 → 仍為 404（handler 進得去、只是沒有這個檔）
                self.assertEqual(self.c.get("/media/aaaaaaaaaa/missing.txt").status_code, 404)

    def test_public_voices_hides_cloned_from_anonymous(self):
        """S1-02：公開 /api/voices 不洩漏私人克隆音色；登入後才可見 cloned。"""
        fixture = {"builtin": [{"id": "v1", "name": "系統", "desc": ""}],
                   "cloned": [{"id": "clone-abc", "name": "私人克隆", "desc": ""}],
                   "source": "fallback"}
        # S2/D29：cloned 可見性＝本人克隆才可見。克隆判定含本地索引（fail-closed）——
        # 無索引紀錄的 catalog cloned 視為他人/不明克隆，登入者也看不到。此處把 clone-abc
        # 登記為登入者（owner）的克隆，驗證「匿名剝除、本人可見」的 S1 契約。
        import reach_video.voices as _voices
        clone_uid = self.owner["id"]
        with tempfile.TemporaryDirectory() as vtmp:
            (Path(vtmp) / "voice_clones.json").write_text(
                json.dumps({"clone-abc": {"created_by": clone_uid, "created_at": "2026-11-30T00:00:00Z"}}),
                encoding="utf-8")
            with mock.patch("reach_video.voices.catalog", return_value=fixture), \
                 mock.patch.object(_voices, "DATA", Path(vtmp)):
                anon_resp = self.client_factory().get("/api/voices")
                anon = anon_resp.get_json()
                self.assertEqual(anon["cloned"], [])
                self.assertEqual([v["id"] for v in anon["builtin"]], ["v1"])
                self.login(self.c)
                got_resp = self.c.get("/api/voices")
                got = got_resp.get_json()
                self.assertEqual([v["id"] for v in got["cloned"]], ["clone-abc"])
        # S1-F2：兩種身分的回應都不得被共用快取（登入者含 cloned），且快取層須依 Cookie 分桶。
        for resp in (anon_resp, got_resp):
            self.assertIn("no-store", resp.headers.get("Cache-Control", ""))
            self.assertIn("Cookie", resp.headers.get("Vary", ""))

    def test_public_voices_hides_cloned_when_db_unconfigured(self):
        """S1-02b：DB 未設定時，公開 /api/voices 仍剝除 cloned（fail-closed，不得 fail-open 洩漏）。"""
        fixture = {"builtin": [{"id": "v1", "name": "系統", "desc": ""}],
                   "cloned": [{"id": "clone-abc", "name": "私人克隆", "desc": ""}],
                   "source": "fallback"}
        with mock.patch("reach_video.voices.catalog", return_value=fixture), \
                mock.patch.object(self.http.db, "configured", return_value=False):
            anon = self.client_factory().get("/api/voices").get_json()
        self.assertEqual(anon["cloned"], [])
        self.assertEqual([v["id"] for v in anon["builtin"]], ["v1"])

    def test_login_page_without_db_and_stale_cookie_is_200(self):
        """S1-R2-B2：DB 未設定但瀏覽器殘留 session cookie，公開 /login 不得 500（按未登入處理）。"""
        with mock.patch.dict(os.environ, {"DATABASE_URL": ""}):
            c = self.client_factory()
            c.set_cookie(self.http.COOKIE, "stale-cookie")
            self.assertEqual(c.get("/login").status_code, 200)

    def test_public_voices_survives_session_resolution_failure(self):
        """S1-R2-B4：DB 暫時不可用＋帶 session cookie，公開 /api/voices 仍 200 且 cloned=[]（不得 500）。"""
        fixture = {"builtin": [{"id": "v1", "name": "系統", "desc": ""}],
                   "cloned": [{"id": "clone-abc", "name": "私人克隆", "desc": ""}],
                   "source": "fallback"}
        with mock.patch("reach_video.voices.catalog", return_value=fixture), \
                mock.patch.object(self.http.service, "session_user", side_effect=RuntimeError("pg down")):
            c = self.client_factory()
            c.set_cookie(self.http.COOKIE, "some-cookie")
            r = c.get("/api/voices")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["cloned"], [])
        self.assertEqual([v["id"] for v in r.get_json()["builtin"]], ["v1"])

    def test_config_key_mask_owner_sees_member_and_anonymous_hidden(self):
        """S1-R2-B3：/api/config 已在公開 allowlist，redact 仍須依身分：owner 可見 key_mask、member／匿名剝除。"""
        import app as appmod
        with mock.patch.object(appmod, "public_config", return_value={"providers": [{"key_mask": "MASK"}]}):
            self.login(self.c)
            owner = self.c.get("/api/config").get_json()
            self.assertEqual(owner["providers"][0]["key_mask"], "MASK")
            anon = self.client_factory().get("/api/config").get_json()
            self.assertNotIn("key_mask", anon["providers"][0])
        m = self.member()
        with mock.patch.object(appmod, "public_config", return_value={"providers": [{"key_mask": "MASK"}]}):
            self.assertNotIn("key_mask", m.get("/api/config").get_json()["providers"][0])

    # --- login
    def test_bootstrap_only_once_and_no_default_password(self):
        with self.assertRaises(self.service.IamError):
            self.service.bootstrap_owner("x@example.com", PW)
        with self.assertRaises(self.service.IamError):
            self.service.check_password_policy("short")

    def test_login_ok_sets_httponly_cookie_and_me(self):
        r = self.login(self.c)
        self.assertEqual(r.status_code, 200)
        cookie = r.headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Lax", cookie)
        self.assertEqual(self.c.get("/api/auth/me").get_json()["user"]["email"], "boss@example.com")

    def test_failures_are_indistinguishable(self):
        a = self.login(self.c, "nobody@example.com", PW)
        b = self.login(self.c, "boss@example.com", "wrong-password-1")
        self.assertEqual((a.status_code, a.get_json()), (b.status_code, b.get_json()))

    def test_lockout_after_five_failures_even_with_right_password(self):
        for _ in range(5):
            self.login(self.c, pw="wrong-password-1")
        self.assertEqual(self.login(self.c).status_code, 401)

    def test_ip_rate_limit(self):
        codes = {self.login(self.c, f"u{i}@example.com", "x").status_code for i in range(25)}
        self.assertIn(429, codes)

    def test_session_token_stored_hashed(self):
        self.login(self.c)
        token = self.c.get_cookie("reach_session").value
        with self.db.tx() as cur:
            cur.execute("SELECT token_hash FROM sessions")
            self.assertEqual([r["token_hash"] for r in cur.fetchall()], [self.service.digest(token)])
            self.assertNotEqual(self.service.digest(token), token)

    def test_logout_revokes_session(self):
        self.login(self.c)
        pub_pid, priv_pid = self._vis_fixtures(self.member())  # r1 P3：列表非空才有意義
        self.assertEqual(self.c.post("/api/auth/logout", headers=H).status_code, 200)
        # PUB-01：匿名列表放行為 200（唯讀 public、role=None）；session 已撤銷的證據
        # 改用「寫入 401」——登出前同一 client 寫入是 200/40x 授權層結果，登出後必 401。
        r = self.c.get("/api/projects")
        self.assertEqual(r.status_code, 200)
        projects = r.get_json()["projects"]
        self.assertIn(pub_pid, [p["id"] for p in projects])
        self.assertNotIn(priv_pid, [p["id"] for p in projects])
        self.assertTrue(all(p.get("role") is None for p in projects))
        self.assertEqual(self.c.post("/api/projects", json={"idea": "x"}, headers=H).status_code, 401)

    # --- S1.1 r7 finding（D23）：登入後重送路徑的伺服器端身分比對（X-Expected-User）
    def _project_count(self, client=None):
        return len((client or self.c).get("/api/projects").get_json()["projects"])

    def test_project_create_expected_user_match_creates(self):
        self.login(self.c)
        n0 = self._project_count()
        r = self.c.post("/api/projects", json={"idea": "雨夜紙鶴"}, headers={**H, "X-Expected-User": "1"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self._project_count(), n0 + 1)

    def test_project_create_expected_user_mismatch_409_no_create(self):
        self.login(self.c)
        n0 = self._project_count()
        r = self.c.post("/api/projects", json={"idea": "雨夜紙鶴"}, headers={**H, "X-Expected-User": "999"})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json()["error"], "identity_changed")
        self.assertEqual(self._project_count(), n0)

    def test_project_create_expected_user_other_login_uid_409(self):
        # r7 時序模擬：callback 帶另一個登入（uid 1）的身分，但 cookie 已是 member（uid 2）
        m = self.member()
        n0 = self._project_count(m)
        r = m.post("/api/projects", json={"idea": "雨夜紙鶴"}, headers={**H, "X-Expected-User": "1"})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self._project_count(m), n0)

    def test_project_create_without_expected_user_unchanged(self):
        self.login(self.c)
        n0 = self._project_count()
        r = self.c.post("/api/projects", json={"idea": "雨夜紙鶴"}, headers=H)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self._project_count(), n0 + 1)

    def test_project_create_expected_user_empty_or_nonnumeric_409(self):
        self.login(self.c)
        n0 = self._project_count()
        for bad in ("", "abc"):
            r = self.c.post("/api/projects", json={"idea": "雨夜紙鶴"}, headers={**H, "X-Expected-User": bad})
            self.assertEqual(r.status_code, 409, bad)
        self.assertEqual(self._project_count(), n0)

    def test_csrf_blocks_cross_origin_write(self):
        self.login(self.c)
        r = self.c.post("/api/auth/logout", headers={"Origin": "http://evil.example"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.c.post("/api/auth/logout").status_code, 403)  # 無 Origin 也無自訂標頭

    def test_disabled_user_loses_session_immediately(self):
        m = self.member()
        uid = self.service.list_users()[-1]["id"]
        self.service.update_user(self.owner | {"system_role": "owner"}, uid, "disabled", None, None)
        self.assertEqual(m.get("/api/auth/me").status_code, 401)

    # --- RBAC
    def test_member_cannot_touch_providers_or_admin_api(self):
        m = self.member()
        for method, path in (("get", "/api/providers"), ("put", "/api/routing"), ("put", "/api/config/local"), ("post", "/api/config/test"), ("get", "/api/admin/users")):
            r = getattr(m, method)(path, headers=H)
            self.assertEqual(r.status_code, 403, path)

    def test_member_config_has_no_key_mask(self):
        m = self.member()
        self.assertNotIn("key_mask", m.get("/api/config").get_data(as_text=True))

    def test_admin_cannot_promote_admin_or_manage_owner(self):
        inv = self.service.create_invitation(self.owner | {"system_role": "owner"}, "a@example.com", "admin")
        admin = self.service.redeem(inv["token"], PW)
        admin_row = self.service.get_user(admin["id"])
        with self.assertRaises(self.service.IamError):
            self.service.create_invitation(admin_row, "b@example.com", "admin")
        with self.assertRaises(self.service.IamError):
            self.service.update_user(admin_row, self.owner["id"], "disabled", None, None)

    def test_owner_cannot_be_disabled(self):
        with self.assertRaises(self.service.IamError):
            self.service.update_user(self.owner | {"system_role": "owner"}, self.owner["id"], "disabled", None, None)

    # --- invitation / reset / password
    def test_redeem_page_renders_publicly(self):
        """M3-r1 G follow-up：兌換頁匿名可達、含表單與腳本；不做 token 驗證（那是 preview/redeem 的事）。"""
        r = self.c.get("/redeem")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        self.assertIn('id="redeem-form"', html)
        self.assertIn("redeem.js", html)

    def test_redeem_preview_purpose_and_email(self):
        inv = self.service.create_invitation(self.owner | {"system_role": "owner"}, "n@example.com", "member")
        r = self.c.get("/api/auth/redeem/preview?token=" + inv["token"])
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(r.get_json(), {"purpose": "invite", "email": "n@example.com"})

        self.member("m@example.com")  # 建號（reset 需既有使用者）
        uid = self.service.list_users()[-1]["id"]
        reset = self.service.create_reset(self.owner | {"system_role": "owner"}, uid)
        r = self.c.get("/api/auth/redeem/preview?token=" + reset["token"])
        self.assertEqual(r.get_json(), {"purpose": "reset", "email": "m@example.com"})

    def test_redeem_preview_invalid_used_expired(self):
        self.assertEqual(self.c.get("/api/auth/redeem/preview?token=bad").status_code, 400)
        self.assertEqual(self.c.get("/api/auth/redeem/preview").status_code, 400)
        inv = self.service.create_invitation(self.owner | {"system_role": "owner"}, "u@example.com", "member")
        self.service.redeem(inv["token"], PW)
        self.assertEqual(self.c.get("/api/auth/redeem/preview?token=" + inv["token"]).status_code, 400)

    def test_redeem_page_flow_preview_then_redeem_then_login(self):
        """端到端：preview → 頁面 API 兌換 → 新帳號可登入。"""
        inv = self.service.create_invitation(self.owner | {"system_role": "owner"}, "flow@example.com", "member")
        self.assertEqual(self.c.get("/api/auth/redeem/preview?token=" + inv["token"]).status_code, 200)
        r = self.c.post("/api/auth/redeem",
                        json={"token": inv["token"], "password": PW, "display_name": "Flow"},
                        headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(r.get_json()["user"]["email"], "flow@example.com")
        self.assertEqual(self.login(self.client_factory(), "flow@example.com").status_code, 200)

    def test_invite_single_use_and_expiry(self):
        inv = self.service.create_invitation(self.owner | {"system_role": "owner"}, "n@example.com", "member")
        self.service.redeem(inv["token"], PW)
        with self.assertRaises(self.service.IamError):
            self.service.redeem(inv["token"], PW)
        inv2 = self.service.create_invitation(self.owner | {"system_role": "owner"}, "o@example.com", "member")
        with self.db.tx() as cur:
            cur.execute("UPDATE invitations SET expires_at = now() - interval '1 minute' WHERE email = 'o@example.com'")
        with self.assertRaises(self.service.IamError):
            self.service.redeem(inv2["token"], PW)

    def test_reset_changes_password_and_kills_sessions(self):
        m = self.member()
        uid = self.service.list_users()[-1]["id"]
        r = self.service.create_reset(self.owner | {"system_role": "owner"}, uid)
        self.service.redeem(r["token"], "brand-new-password-1")
        self.assertEqual(m.get("/api/auth/me").status_code, 401)
        self.assertEqual(self.login(self.client_factory(), "m@example.com", "brand-new-password-1").status_code, 200)

    def test_change_password_keeps_current_session_only(self):
        self.login(self.c)
        other = self.client_factory()
        self.login(other)
        r = self.c.post("/api/auth/password", json={"current": PW, "new": "another-long-password"}, headers=H)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.c.get("/api/auth/me").status_code, 200)
        self.assertEqual(other.get("/api/auth/me").status_code, 401)

    def test_audit_has_no_secrets(self):
        self.login(self.c)
        self.login(self.c, pw="wrong-password-1")
        text = str(self.service.list_audit())
        self.assertNotIn(PW, text)
        self.assertNotIn("wrong-password-1", text)
        self.assertIn("login_fail", text)

    # --- 資安複審修補
    def test_login_next_rejects_tab_and_control_chars(self):
        for bad in ("/\t/evil.com", "//evil.com", "/\\evil.com", "/a b", "http://evil.com"):
            self.assertEqual(self.http._safe_next(bad), "/", bad)
        self.assertEqual(self.http._safe_next("/studio?x=1"), "/studio?x=1")

    # --- S1-F3：next 必須 query encoding，否則來源參數在登入後遺失
    def test_login_redirect_encodes_next_query(self):
        """F3：匿名受保護頁 → /login?next=…，next 內的 query 必須編碼（否則只剩第一個參數）。"""
        r = self.c.get("/studio?pid=aaaaaaaaaa&tab=voices")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login", r.headers["Location"])
        self.assertIn("next=/studio%3Fpid%3Daaaaaaaaaa%26tab%3Dvoices", r.headers["Location"])

    def test_login_redirect_restores_full_query_after_login(self):
        """F3：登入後依 next 導回完整來源（含所有 query 參數）。"""
        r = self.c.get("/studio?pid=aaaaaaaaaa&tab=voices")
        location = r.headers["Location"]
        self.login(self.c)
        back = self.c.get(location)
        self.assertEqual(back.status_code, 302)
        self.assertTrue(back.headers["Location"].endswith("/studio?pid=aaaaaaaaaa&tab=voices"),
                        back.headers["Location"])

    def test_login_redirect_keeps_trailing_question_mark_in_query_value(self):
        """F3-2：query 值以「?」結尾不可被誤刪（/studio?idea=why? 須原樣保留，Codex finding 2）。"""
        r = self.c.get("/studio?idea=why?")
        self.assertEqual(r.status_code, 302)
        self.assertIn("next=/studio%3Fidea%3Dwhy%3F", r.headers["Location"], r.headers["Location"])
        self.login(self.c)
        back = self.c.get(r.headers["Location"])
        self.assertEqual(back.status_code, 302)
        self.assertTrue(back.headers["Location"].endswith("/studio?idea=why?"), back.headers["Location"])

    def test_login_redirect_preserves_encoded_path_characters(self):
        """F3-3：路徑中已編碼字元（%23）往返後不得變成 fragment 分隔符（Codex r2 finding 4）。

        PUB-01 起 /media/<pid>/<name> 匿名可進 gate（唯讀 public 檢查）→ 不再保證 302，
        改以匿名恆 302 的私人頁 /canvas/… 當車輛路徑驗同一件事。"""
        r = self.c.get("/canvas/a%23b.png?download=1")
        self.assertEqual(r.status_code, 302)
        self.assertIn("next=/canvas/a%2523b.png%3Fdownload%3D1", r.headers["Location"],
                      r.headers["Location"])
        self.login(self.c)
        back = self.c.get(r.headers["Location"])
        self.assertEqual(back.status_code, 302)
        self.assertTrue(back.headers["Location"].endswith("/canvas/a%23b.png?download=1"),
                        back.headers["Location"])

    def test_login_next_encoded_external_host_still_blocked(self):
        """F3：編碼過的 //evil.com 登入後仍必須被 _safe_next 擋回 /（open redirect 防護不放寬）。"""
        self.login(self.c)
        r = self.c.get("/login?next=%2F%2Fevil.com")
        self.assertEqual(r.status_code, 302)
        self.assertNotIn("evil.com", r.headers["Location"])
        self.assertTrue(r.headers["Location"].endswith("/"), r.headers["Location"])

    def test_reset_token_revoked_when_target_role_changes(self):
        inv = self.service.create_invitation(self.owner | {"system_role": "owner"}, "a@example.com", "admin")
        admin = self.service.get_user(self.service.redeem(inv["token"], PW)["id"])
        self.member()
        uid = self.service.list_users()[-1]["id"]
        reset = self.service.create_reset(admin, uid)
        self.service.update_user(self.owner | {"system_role": "owner"}, uid, None, "admin", None)
        with self.assertRaises(self.service.IamError):
            self.service.redeem(reset["token"], "attacker-chosen-password")

    def test_other_reset_tokens_die_after_password_set(self):
        self.member()
        uid = self.service.list_users()[-1]["id"]
        owner = self.owner | {"system_role": "owner"}
        t1 = self.service.create_reset(owner, uid)
        t2 = self.service.create_reset(owner, uid)
        self.service.redeem(t2["token"], "brand-new-password-1")
        with self.assertRaises(self.service.IamError):
            self.service.redeem(t1["token"], "attacker-chosen-password")

    # --- 自助註冊（待核准）
    def _register(self, email="new@example.com", pw=PW, client=None):
        return (client or self.client_factory()).post("/api/auth/register", json={"email": email, "password": pw, "display_name": "N"}, headers=H)

    def test_register_disabled_by_default(self):
        self.assertEqual(self._register().status_code, 403)
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM users WHERE email = 'new@example.com'")
            self.assertEqual(cur.fetchone()["n"], 0)

    def test_register_creates_pending_member_who_cannot_login_until_approved(self):
        with mock.patch.dict(os.environ, {"REGISTRATION_ENABLED": "true"}):
            self.assertEqual(self._register().status_code, 202)
        r = self.login(self.client_factory(), "new@example.com")
        self.assertEqual(r.status_code, 403)
        self.assertIn("核准", r.get_json()["error"])
        wrong = self.login(self.client_factory(), "new@example.com", "wrong-password-1")
        self.assertEqual(wrong.status_code, 401)  # 密碼錯誤不得得知帳號存在
        uid = self.service.list_users()[-1]["id"]
        self.service.update_user(self.owner | {"system_role": "owner"}, uid, "active", None, None)
        ok = self.client_factory()
        self.assertEqual(self.login(ok, "new@example.com").status_code, 200)
        self.assertEqual(ok.get("/api/auth/me").get_json()["user"]["system_role"], "member")

    def test_register_duplicate_email_is_indistinguishable_and_harmless(self):
        with mock.patch.dict(os.environ, {"REGISTRATION_ENABLED": "true"}):
            r = self._register("boss@example.com", "attacker-chosen-password")
            self.assertEqual(r.status_code, 202)
        self.assertEqual(self.login(self.client_factory()).status_code, 200)  # Owner 密碼未被覆蓋
        self.assertEqual(self.login(self.client_factory(), pw="attacker-chosen-password").status_code, 401)

    def test_register_rate_limited_and_pending_cap(self):
        with mock.patch.dict(os.environ, {"REGISTRATION_ENABLED": "true"}):
            codes = [self._register(f"u{i}@example.com").status_code for i in range(7)]
            self.assertEqual(codes[:5], [202] * 5)
            self.assertEqual(codes[5], 429)
            self.http._attempts.clear()
            with mock.patch.object(self.service, "MAX_PENDING", 5):
                self.assertEqual(self._register("cap@example.com").status_code, 503)

    def test_register_rejects_weak_password_and_bad_email(self):
        with mock.patch.dict(os.environ, {"REGISTRATION_ENABLED": "true"}):
            self.assertEqual(self._register(pw="short").status_code, 400)
            self.assertEqual(self._register("not-an-email").status_code, 400)

    def test_pending_user_cannot_use_reset_to_bypass_approval(self):
        with mock.patch.dict(os.environ, {"REGISTRATION_ENABLED": "true"}):
            self._register()
        uid = self.service.list_users()[-1]["id"]
        r = self.service.create_reset(self.owner | {"system_role": "owner"}, uid)
        self.service.redeem(r["token"], "brand-new-password-1")
        self.assertEqual(self.login(self.client_factory(), "new@example.com", "brand-new-password-1").status_code, 403)

    def test_change_password_wrong_current_counts_toward_lockout(self):
        self.login(self.c)
        for _ in range(5):
            self.assertEqual(self.c.post("/api/auth/password", json={"current": "nope-nope-nope", "new": "another-long-password"}, headers=H).status_code, 403)
        self.assertEqual(self.login(self.client_factory()).status_code, 401)

    def test_cli_unlock_recovers_locked_owner(self):
        for _ in range(5):
            self.login(self.c, pw="wrong-password-1")
        self.assertEqual(self.login(self.c).status_code, 401)
        self.service.unlock_account("boss@example.com")
        self.assertEqual(self.login(self.c).status_code, 200)

    def test_wrong_typed_fields_do_not_500(self):
        r = self.c.post("/api/auth/login", json={"email": ["x"], "password": 5}, headers=H)
        self.assertEqual(r.status_code, 401)

    def test_unknown_login_not_audited_with_input(self):
        self.login(self.c, "typed-my-password@example.com", "x")
        self.assertNotIn("typed-my-password", str(self.service.list_audit()))

    def test_non_ascii_email_rejected_cleanly(self):
        with self.assertRaises(self.service.IamError):
            self.service.normalize_email("İ@example.com")

    def test_login_page_not_frameable_or_cached(self):
        r = self.c.get("/login")
        self.assertEqual(r.headers["X-Frame-Options"], "DENY")
        self.assertEqual(r.headers["Cache-Control"], "no-store")

    def test_production_cookie_is_secure_by_default(self):
        r = self.login(self.c)
        self.assertIn("Secure", r.headers["Set-Cookie"])


class IamGateMutationTest(unittest.TestCase):
    """F08：Adopt／Bind 需登入身份。不需 Postgres——直接對 gate 的 mutation policy 測行為。"""

    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "production"})
        cls.env.start()
        from reach_video.iam import http
        cls.http = http

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def _gate(self, path, method="POST"):
        import app as appmod
        with appmod.app.test_request_context(path, method=method,
                                             headers={"X-Requested-With": "fetch"}):
            return self.http.gate()

    def _anon_production(self):
        """模擬已設 DB、但 session 匿名（session_user 回 None）。"""
        stack = mock.patch.object(self.http.db, "configured", return_value=True)
        stack2 = mock.patch.object(self.http.service, "session_user", return_value=None)
        return stack, stack2

    def test_anonymous_adopt_bind_denied(self):
        stack, stack2 = self._anon_production()
        with stack, stack2:
            for path in ("/api/projects/aaaaaaaaaa/canvas/N1/adopt",
                         "/api/projects/aaaaaaaaaa/canvas/N1/bind"):
                resp = self._gate(path)
                self.assertEqual(resp[1], 401, path)

    def test_logged_in_adopt_bind_allowed_through_gate(self):
        user = {"session_id": "s1", "system_role": "member"}
        with mock.patch.object(self.http.db, "configured", return_value=True), \
                mock.patch.object(self.http.service, "session_user", return_value=user):
            for path in ("/api/projects/aaaaaaaaaa/canvas/N1/adopt",
                         "/api/projects/aaaaaaaaaa/canvas/N1/bind"):
                self.assertIsNone(self._gate(path), path)

    def test_generation_paths_still_denied_anonymously(self):
        """回歸：既有生成動作的匿名擋法不因 F08 改動而失效。"""
        stack, stack2 = self._anon_production()
        with stack, stack2:
            self.assertEqual(self._gate("/api/canvas/run")[1], 401)
            self.assertEqual(self._gate("/api/projects")[1], 401)


if __name__ == "__main__":
    unittest.main()
