"""IAM Phase 1 測試：需要 Postgres（TEST_DATABASE_URL，預設指向 Docker 的 reach_iam_test）。"""
import os
import unittest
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

    # --- gate
    def test_anonymous_api_and_page_denied(self):
        self.assertEqual(self.c.get("/api/projects").status_code, 401)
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
        self.assertEqual(self.c.post("/api/auth/logout", headers=H).status_code, 200)
        self.assertEqual(self.c.get("/api/projects").status_code, 401)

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
