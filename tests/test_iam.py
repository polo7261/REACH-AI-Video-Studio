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


if __name__ == "__main__":
    unittest.main()
