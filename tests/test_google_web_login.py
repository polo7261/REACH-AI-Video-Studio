"""網頁 Google 登入（/oauth/login/google/web＋callback 的 web: 分支）。不連 Google、不連 DB（全 mock）。"""
import os
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlparse


class GoogleWebLoginTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development",
                                               "OAUTH_ENABLED": "false", "REACH_BASE_URL": "http://localhost:35350"})
        cls.env.start()
        import app as appmod
        from reach_video.iam import oauth as asvc
        from reach_video.iam import oauth_http
        cls.appmod, cls.asvc, cls.http = appmod, asvc, oauth_http
        cls.client = appmod.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def test_unconfigured_redirects_back_with_flag(self):
        with mock.patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "", "GOOGLE_CLIENT_SECRET": ""}):
            r = self.client.get("/oauth/login/google/web?next=/studio")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/studio?auth_error=google_unconfigured", r.headers["Location"])

    def _start(self, nxt="/studio?pid=x"):
        disc = {"authorization_endpoint": "https://accounts.example/auth"}
        with mock.patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "cid", "GOOGLE_CLIENT_SECRET": "sec"}), \
                mock.patch.object(self.asvc, "google_discovery", return_value=disc):
            return self.client.get("/oauth/login/google/web", query_string={"next": nxt})

    def test_start_works_even_when_oauth_disabled(self):
        r = self._start()
        self.assertEqual(r.status_code, 302)
        u = urlparse(r.headers["Location"])
        q = parse_qs(u.query)
        self.assertEqual(u.netloc, "accounts.example")
        self.assertTrue(q["state"][0].startswith("web:"))
        self.assertEqual(q["redirect_uri"][0], "http://localhost:35350/oauth/callback/google")
        cookies = " ".join(r.headers.getlist("Set-Cookie"))
        self.assertIn("reach_oauth_state=", cookies)
        self.assertIn("reach_google_web=", cookies)

    def test_open_redirect_blocked(self):
        with mock.patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "", "GOOGLE_CLIENT_SECRET": ""}):
            r = self.client.get("/oauth/login/google/web?next=//evil.example/x")
        self.assertTrue(r.headers["Location"].startswith("/?auth_error="))

    def test_callback_bad_state(self):
        with mock.patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "cid", "GOOGLE_CLIENT_SECRET": "sec"}):
            r = self.client.get("/oauth/callback/google?state=web:zzz&code=c")
        self.assertIn("auth_error=google_state", r.headers["Location"])

    def _callback(self, result, user=None):
        r = self._start("/studio")
        q = parse_qs(urlparse(r.headers["Location"]).query)
        state = q["state"][0]
        with mock.patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "cid", "GOOGLE_CLIENT_SECRET": "sec"}), \
                mock.patch.object(self.http, "_google_claims",
                                  return_value={"email_verified": True, "sub": "s1", "iss": "https://accounts.google.com",
                                                "email": "a@b.com", "name": "A"}), \
                mock.patch.object(self.asvc, "google_web_account", return_value=(result, user)), \
                mock.patch.object(self.http.service, "create_session", return_value="TOKEN"):
            return self.client.get("/oauth/callback/google", query_string={"state": state, "code": "c"})

    def test_callback_ok_sets_session(self):
        r = self._callback("ok", {"id": 7})
        self.assertIn("/studio?auth=google_ok", r.headers["Location"])
        self.assertIn("TOKEN", " ".join(r.headers.getlist("Set-Cookie")))

    def test_callback_pending(self):
        r = self._callback("pending")
        self.assertIn("auth=pending", r.headers["Location"])
        self.assertNotIn("TOKEN", " ".join(r.headers.getlist("Set-Cookie")))

    def test_callback_closed(self):
        r = self._callback("closed")
        self.assertIn("auth_error=google_closed", r.headers["Location"])

    def test_mcp_flow_still_gated(self):
        r = self.client.get("/oauth/callback/google?state=abc:def&code=c")
        self.assertEqual(r.status_code, 404)


if __name__ == "__main__":
    unittest.main()
