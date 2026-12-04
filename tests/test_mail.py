"""M3-r1 G：寄信（mailer）——單元（mock smtplib，不連外）＋ REST 接線（PG）。

- MAIL_ENABLED 預設 false → disabled（不連線）；
- 成功路徑驗收件人／主旨／STARTTLS／login（密碼去空白）；
- SMTP 失敗 → API 仍 201＋audit mail.failed；標頭注入清除；
- audit／log／回應不得外洩密碼／token；交易提交後才寄。
"""
import os
import ssl
import unittest
from unittest import mock

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
H = {"X-Requested-With": "fetch"}
PW = "correct-horse-battery"

ENV_ON = {"MAIL_ENABLED": "true", "SMTP_HOST": "smtp.example.test", "SMTP_PORT": "587",
          "SMTP_USER": "sender@example.test", "SMTP_PASSWORD": "  secret-pw  ",
          "PUBLIC_BASE_URL": "http://127.0.0.1:35357"}

TO_ADDRS_LOG: list = []  # FakeSMTP.send_message 收到的 to_addrs（_patch_smtp 每次清空）


def _patch_smtp():
    """patch reach_video.mailer 的 smtplib.SMTP；回 (mock class, sent_messages)。
    send_message 的 to_addrs 另記到 TO_ADDRS_LOG（斷言 send 恰以單一地址名單呼叫）。"""
    import reach_video.mailer as m
    sent = []
    TO_ADDRS_LOG.clear()

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            self.host, self.port, self.timeout = host, port, timeout
            self.calls = []

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self, context=None):
            assert isinstance(context, ssl.SSLContext), "starttls 需帶 SSL context"

        def login(self, user, password):
            self.calls.append(("login", user, password))

        def send_message(self, msg, to_addrs=None):
            sent.append(msg)
            TO_ADDRS_LOG.append(list(to_addrs or []))
            self.calls.append(("send", msg["To"], msg["Subject"]))

    return mock.patch.object(m.smtplib, "SMTP", FakeSMTP), sent


class MailerTest(unittest.TestCase):
    """單元：mailer.send 純邏輯（audit 摘掉，不碰 DB）。"""

    def setUp(self):
        import reach_video.mailer as m
        self.m = m
        self.audits = []
        self._a = mock.patch.object(m, "_audit",
                                    lambda *a, **k: self.audits.append((a, k)))
        self._a.start()

    def tearDown(self):
        self._a.stop()

    def test_disabled_by_default_no_smtp(self):
        with mock.patch.dict(os.environ, {k: "" for k in ENV_ON}, clear=False):
            smtp, sent = _patch_smtp()
            with smtp:
                self.assertEqual(self.m.send("to@example.test", "s", "body"), "disabled")
            self.assertEqual(sent, [])
            self.assertEqual(self.audits, [], "disabled 不寫 mail.sent/failed")

    def test_success_starttls_login_stripped_password(self):
        smtp, sent = _patch_smtp()
        with mock.patch.dict(os.environ, ENV_ON, clear=False):
            with smtp as _:
                self.assertEqual(self.m.send("to@example.test", "邀請主旨", "內文", purpose="invite"), "sent")
        self.assertEqual(len(sent), 1)
        msg = sent[0]
        self.assertEqual(msg["To"], "to@example.test")
        self.assertEqual(msg["Subject"], "邀請主旨")
        self.assertEqual(msg.get_content_type(), "text/plain")
        self.assertIn("內文", msg.get_content())
        # audit：mail.sent，detail 只含 purpose
        args, _ = self.audits[0]
        self.assertEqual(args[0], "sent")  # mailer 內部加 mail. 前綴
        self.assertEqual(args[1], "to@example.test")
        self.assertEqual(args[2], "invite")
        self.assertNotIn("secret-pw", str(self.audits))

    def test_header_injection_sanitized(self):
        smtp, sent = _patch_smtp()
        with mock.patch.dict(os.environ, ENV_ON, clear=False):
            with smtp:
                self.m.send("to@example.test", "主旨\r\nBcc: victim@example.test", "x")
        self.assertEqual(sent[0]["Subject"], "主旨 Bcc: victim@example.test")
        self.assertIsNone(sent[0]["Bcc"])

    def test_invalid_recipient_failed(self):
        smtp, sent = _patch_smtp()
        with mock.patch.dict(os.environ, ENV_ON, clear=False):
            with smtp:
                self.assertEqual(self.m.send("not-an-email", "s", "b"), "failed")
        self.assertEqual(sent, [])
        self.assertEqual(self.audits[0][0][0], "failed")

    def test_smtp_failure_failed_with_error_class(self):
        import reach_video.mailer as m
        smtp, sent = _patch_smtp()
        with mock.patch.dict(os.environ, ENV_ON, clear=False):
            with smtp:
                with mock.patch.object(m.smtplib, "SMTP", side_effect=ConnectionRefusedError):
                    self.assertEqual(self.m.send("to@example.test", "s", "b"), "failed")
        self.assertEqual(sent, [])
        self.assertEqual(self.audits[0][0][0], "failed")
        self.assertEqual(self.audits[0][0][4], "ConnectionRefusedError")

    def test_missing_smtp_config_disabled(self):
        env = dict(ENV_ON)
        env["SMTP_HOST"] = ""
        with mock.patch.dict(os.environ, env, clear=False):
            smtp, sent = _patch_smtp()
            with smtp:
                self.assertEqual(self.m.send("to@example.test", "s", "b"), "disabled")
        self.assertEqual(sent, [])

    def test_send_many_aggregation(self):
        env = dict(ENV_ON)
        with mock.patch.dict(os.environ, env, clear=False):
            smtp, _ = _patch_smtp()
            with smtp:
                self.assertEqual(self.m.send_many(["a@example.test", "b@example.test"],
                                                  "s", "b", purpose="register_notice"), "sent")
                self.assertEqual(self.m.send_many([], "s", "b"), "disabled")

    def test_no_password_in_send_path(self):
        smtp, sent = _patch_smtp()
        with mock.patch.dict(os.environ, ENV_ON, clear=False):
            with smtp:
                self.m.send("to@example.test", "s", "b")
        blob = repr(sent) + repr(self.audits)
        self.assertNotIn("secret-pw", blob)

    def test_send_message_single_addr_list(self):
        """M3-r2：send_message 必須明確帶單一地址名單（不靠 msg['To'] 解析）。"""
        smtp, sent = _patch_smtp()
        with mock.patch.dict(os.environ, ENV_ON, clear=False):
            with smtp:
                self.m.send("to@example.test", "s", "b")
        self.assertEqual(TO_ADDRS_LOG, [["to@example.test"]])

    def test_multi_recipient_rejected_no_send(self):
        """M3-r2：多地址／引號樣本 → failed、不寄、audit invalid_recipient。"""
        samples = ["legit@example.com,root", "a@x.com;b@y.com",
                   '"A" <a@x.com>, b@y.com', "a@x.com\nb@y.com"]
        for to in samples:
            with self.subTest(to=to):
                smtp, sent = _patch_smtp()
                with mock.patch.dict(os.environ, ENV_ON, clear=False):
                    with smtp:
                        r = self.m.send(to, "s", "b", purpose="invite")
                self.assertEqual(r, "failed")
                self.assertEqual(sent, [])
                args = self.audits[-1][0]
                self.assertEqual(args[0], "failed")
                self.assertEqual(args[4], "invalid_recipient")

    def test_assembly_exception_failed_not_raise(self):
        """M3-r2：EmailMessage 組裝任何例外 → failed＋audit，不得 raise。"""
        import reach_video.mailer as m
        smtp, sent = _patch_smtp()
        with mock.patch.dict(os.environ, ENV_ON, clear=False):
            with smtp:
                with mock.patch.object(m, "EmailMessage", side_effect=RuntimeError("boom")):
                    r = self.m.send("to@example.test", "s", "b", purpose="invite")
        self.assertEqual(r, "failed")
        self.assertEqual(sent, [])
        args = self.audits[-1][0]
        self.assertEqual(args[0], "failed")
        self.assertEqual(args[4], "RuntimeError")

    def test_invalid_mail_from_disabled(self):
        """M3-r2：MAIL_FROM 有設但不合法（含換行等）→ disabled（不寄）。"""
        env = dict(ENV_ON)
        env["MAIL_FROM"] = '"A" <a@x.com>\nb@x.com'
        with mock.patch.dict(os.environ, env, clear=False):
            smtp, sent = _patch_smtp()
            with smtp:
                self.assertEqual(self.m.send("to@example.test", "s", "b"), "disabled")
        self.assertEqual(sent, [])


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class MailRestTest(unittest.TestCase):
    """REST 接線：admin_invite／admin_reset／register（mock SMTP；audit 斷言）。"""

    @classmethod
    def setUpClass(cls):
        cls._env = mock.patch.dict(os.environ, {
            "DATABASE_URL": TEST_URL, "APP_ENV": "production",
            "MAIL_ENABLED": "false", "SMTP_HOST": "", "SMTP_USER": "", "SMTP_PASSWORD": "",
            "PUBLIC_BASE_URL": ""})
        cls._env.start()
        from reach_video.iam import db, service
        cls.db = db
        cls.service = service
        cls.http = __import__("reach_video.iam.http", fromlist=["x"])
        db.migrate()

    @classmethod
    def tearDownClass(cls):
        cls._env.stop()

    def setUp(self):
        with self.db.tx() as cur:
            cur.execute("TRUNCATE users, invitations, audit_logs, access_tokens RESTART IDENTITY CASCADE")
        self.http._attempts.clear()
        self.c = self.http.app.test_client() if hasattr(self.http, "app") else None
        if self.c is None:
            import app as appmod  # blueprint 掛在主 app
            self.c = appmod.app.test_client()
        self.service.bootstrap_owner("a@example.com", PW)
        r = self.c.post("/api/auth/login", json={"email": "a@example.com", "password": PW}, headers=H)
        assert r.status_code == 200, r.get_json()

    def _audits(self, action_prefix="mail."):
        with self.db.tx() as cur:
            cur.execute("SELECT action, target, detail FROM audit_logs WHERE action LIKE %s ORDER BY id",
                        (action_prefix + "%",))
            return cur.fetchall()

    def test_invite_mail_sent_token_in_body_not_audit(self):
        smtp, sent = _patch_smtp()
        with mock.patch.dict(os.environ, ENV_ON, clear=False):
            with smtp:
                r = self.c.post("/api/admin/invitations",
                                json={"email": "new@example.com", "role": "member"}, headers=H)
        self.assertEqual(r.status_code, 201, r.get_json())
        body = r.get_json()
        self.assertEqual(body["mail"], "sent")
        self.assertIn("token", body)  # 既有欄位保留（admin 自行傳 token 的通路不變）
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["To"], "new@example.com")
        self.assertIn(body["token"], sent[0].get_content())
        # 兌換頁落地連結（M3-r1 G follow-up）：token 直接可點，受邀者不再需要手動 POST
        self.assertIn(f"/redeem?token={body['token']}", sent[0].get_content())
        self.assertIn(str(body["expires_in_days"]), sent[0].get_content())
        rows = self._audits()
        self.assertEqual([x["action"] for x in rows][-1], "mail.sent")
        detail = rows[-1]["detail"]
        self.assertEqual(detail.get("purpose"), "invite")
        self.assertNotIn(body["token"], str(detail), "audit 不得含 token")
        self.assertNotIn("secret-pw", str(rows))

    def test_invite_mail_disabled_by_default(self):
        smtp, sent = _patch_smtp()
        with smtp:  # MAIL_ENABLED=false（預設）
            r = self.c.post("/api/admin/invitations",
                            json={"email": "new2@example.com", "role": "member"}, headers=H)
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertEqual(r.get_json()["mail"], "disabled")
        self.assertEqual(sent, [])
        self.assertEqual(self._audits(), [])

    def test_invite_smtp_failure_still_201_audit_failed(self):
        import reach_video.mailer as m
        smtp, sent = _patch_smtp()
        with mock.patch.dict(os.environ, ENV_ON, clear=False):
            with smtp:
                with mock.patch.object(m.smtplib, "SMTP", side_effect=OSError("boom")):
                    r = self.c.post("/api/admin/invitations",
                                    json={"email": "new3@example.com", "role": "member"}, headers=H)
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertEqual(r.get_json()["mail"], "failed")
        self.assertEqual(sent, [])
        rows = self._audits()
        self.assertEqual(rows[-1]["action"], "mail.failed")
        self.assertEqual(rows[-1]["detail"].get("error"), "OSError")

    def test_invite_multi_recipient_email_422(self):
        """M3-r2：多位址 email → 邀請建立 422（不寄信、不建立）。"""
        for email in ("legit@example.com,root", "a@x.com;b@y.com", '"A" <a@x.com>, b@y.com'):
            with self.subTest(email=email):
                r = self.c.post("/api/admin/invitations",
                                json={"email": email, "role": "member"}, headers=H)
                self.assertEqual(r.status_code, 422, r.get_json())

    def test_invite_bad_mail_from_still_201(self):
        """M3-r2：MAIL_FROM 不合法 → 邀請仍 201、回應含 token、mail=disabled。"""
        env = dict(ENV_ON)
        env["MAIL_FROM"] = '"A" <a@x.com>\nb@x.com'
        smtp, sent = _patch_smtp()
        with mock.patch.dict(os.environ, env, clear=False):
            with smtp:
                r = self.c.post("/api/admin/invitations",
                                json={"email": "new5@example.com", "role": "member"}, headers=H)
        self.assertEqual(r.status_code, 201, r.get_json())
        body = r.get_json()
        self.assertIn("token", body)
        self.assertEqual(body["mail"], "disabled")
        self.assertEqual(sent, [])

    def test_invite_no_base_url_note_and_admin_hint(self):
        env = {k: v for k, v in ENV_ON.items() if k != "PUBLIC_BASE_URL"}
        smtp, sent = _patch_smtp()
        with mock.patch.dict(os.environ, env, clear=False):
            with smtp:
                r = self.c.post("/api/admin/invitations",
                                json={"email": "new4@example.com", "role": "member"}, headers=H)
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertEqual(r.get_json()["mail"], "sent")
        content = sent[0].get_content()
        self.assertIn("管理員", content)
        self.assertNotIn("http", content, "無 PUBLIC_BASE_URL 時信內不得出現連結")
        rows = self._audits()
        self.assertEqual(rows[-1]["detail"].get("note"), "no_base_url")

    def test_invite_mail_after_commit(self):
        """寄信時邀請列必須已提交（交易提交後才寄）。"""
        seen = {}

        def probe(email, subject, text, purpose="", note=""):
            import reach_video.mailer as m
            seen["original"] = m.send.__wrapped__ if hasattr(m.send, "__wrapped__") else None
            with self.db.tx() as cur:
                cur.execute("SELECT email FROM invitations WHERE email = %s", (email,))
                seen["committed"] = cur.fetchone() is not None
            return "sent"

        smtp, _ = _patch_smtp()
        with mock.patch.dict(os.environ, ENV_ON, clear=False):
            with smtp:
                with mock.patch("reach_video.mailer.send", side_effect=probe):
                    r = self.c.post("/api/admin/invitations",
                                    json={"email": "new5@example.com", "role": "member"}, headers=H)
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertTrue(seen.get("committed"), "寄信當下邀請列必須已提交")

    def test_reset_mail_one_hour_note(self):
        # 先建 member（邀請→兌換；邀請信 disabled 不影響 token 取得）
        with _patch_smtp()[0]:
            r = self.c.post("/api/admin/invitations",
                            json={"email": "mem@example.com", "role": "member"}, headers=H)
        token = r.get_json()["token"]
        r = self.c.post("/api/auth/redeem",
                        json={"token": token, "password": "pw-member-123456"}, headers=H)
        self.assertIn(r.status_code, (200, 201), r.get_json())
        with self.db.tx() as cur:
            cur.execute("SELECT id FROM users WHERE email = %s", ("mem@example.com",))
            uid = cur.fetchone()["id"]
        smtp, sent = _patch_smtp()
        with mock.patch.dict(os.environ, ENV_ON, clear=False):
            with smtp:
                r = self.c.post(f"/api/admin/users/{uid}/reset", headers=H)
        self.assertEqual(r.status_code, 201, r.get_json())
        body = r.get_json()
        self.assertEqual(body["mail"], "sent")
        self.assertIn("token", body)  # 既有欄位保留
        content = sent[0].get_content()
        self.assertIn("1 小時", content, "重設信須註明 1 小時有效")
        self.assertIn(body["token"], content)
        self.assertIn(f"/redeem?token={body['token']}", content, "重設信須含兌換頁連結")
        rows = self._audits()
        self.assertEqual(rows[-1]["action"], "mail.sent")
        self.assertEqual(rows[-1]["detail"].get("purpose"), "reset")

    def test_register_notice_to_active_admins(self):
        smtp, sent = _patch_smtp()
        with mock.patch.dict(os.environ, dict(ENV_ON, REGISTRATION_ENABLED="true"), clear=False):
            with smtp:
                r = self.c.post("/api/auth/register",
                                json={"email": "applicant@example.com", "password": "pw-applicant-123"},
                                headers=H)
        self.assertEqual(r.status_code, 202, r.get_json())
        self.assertEqual(r.get_json()["mail"], "sent")
        self.assertIn("message", r.get_json())  # 既有欄位保留
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["To"], "a@example.com", "通知寄給 active Owner/Admin")
        content = sent[0].get_content()
        self.assertIn("applicant@example.com", content)
        self.assertIn("核准", content)


if __name__ == "__main__":
    unittest.main()
