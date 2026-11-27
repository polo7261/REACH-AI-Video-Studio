"""Second Opinion 審查發現的回歸測試：redirect、URL 秘密、token 遮蔽、數值驗證、設定檔損壞。"""
import io
import json
import os
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from reach_cli.main import main

TOKEN = "tok-AbCdEf123456"
OTHER_SEEN = []


class Other(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        OTHER_SEEN.append(self.headers.get("Authorization"))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"{}")


class Main(BaseHTTPRequestHandler):
    other_port = 0

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/api/config":
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{self.other_port}/steal")
            self.end_headers()
        elif self.path == "/api/drop":
            self.connection.close()
        else:
            body = json.dumps({"error": f"bad auth {self.headers.get('Authorization')}"}).encode()
            self.send_response(400)
            self.end_headers()
            self.wfile.write(body)


def call(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class HardeningTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.other = HTTPServer(("127.0.0.1", 0), Other)
        Main.other_port = cls.other.server_port
        cls.main = HTTPServer(("127.0.0.1", 0), Main)
        for s in (cls.other, cls.main):
            threading.Thread(target=s.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.main.server_port}"

    @classmethod
    def tearDownClass(cls):
        for s in (cls.other, cls.main):
            s.shutdown()
            s.server_close()

    def setUp(self):
        OTHER_SEEN.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = os.path.join(self.tmp.name, "c.json")
        patcher = mock.patch.dict(os.environ, {"REACH_CLI_CONFIG": self.cfg, "REACH_TOKEN": TOKEN})
        patcher.start()
        self.addCleanup(patcher.stop)
        for k in ("REACH_BASE_URL", "REACH_PROFILE"):
            os.environ.pop(k, None)

    def test_redirect_not_followed_and_token_not_forwarded(self):
        code, _, _ = call("--base-url", self.base, "doctor")
        self.assertNotEqual(code, 0)
        self.assertEqual(OTHER_SEEN, [])

    def test_server_error_text_redacts_token(self):
        code, _, err = call("--base-url", self.base, "job", "get", "b" * 12)
        self.assertNotEqual(code, 0)
        self.assertNotIn(TOKEN, err)

    def test_url_with_secret_rejected(self):
        for bad in ("https://u:p@h:1", "https://h:1?token=x", "http://h:bad", "h:1", "http://[::1"):
            code, _, err = call("profile", "add", "x", "--url", bad)
            self.assertEqual(code, 2, bad)
            self.assertFalse(json.loads(err)["ok"], bad)
        self.assertFalse(os.path.exists(self.cfg))

    def test_invalid_numbers_exit_2_json(self):
        for argv in (["--timeout", "nan"], ["--timeout", "-1"], ["--timeout", "inf"]):
            code, _, err = call("--base-url", self.base, *argv, "doctor")
            self.assertEqual(code, 2, argv)
            self.assertFalse(json.loads(err)["ok"])
        for dur in ("0", "-1", "nan", "inf"):
            code, out, _ = call("--base-url", self.base, "project", "create", "--idea", "x", "--duration", dur, "--dry-run")
            self.assertEqual(code, 2, dur)
            self.assertEqual(out, "")

    def test_malformed_config_is_usage_error(self):
        with open(self.cfg, "w") as f:
            f.write("[]")
        code, _, err = call("profile", "list")
        self.assertEqual(code, 2)
        self.assertFalse(json.loads(err)["ok"])

    def test_broken_active_profile_can_still_be_removed(self):
        with open(self.cfg, "w") as f:
            json.dump({"active": "bad", "profiles": {"bad": {"url": "http://[::1", "token_env": "REACH_TOKEN"}}}, f)
        self.assertEqual(call("doctor")[0], 2)
        self.assertEqual(call("profile", "remove", "bad")[0], 0)

    def test_dropped_connection_is_json_exit_3(self):
        from reach_cli.client import Client

        with self.assertRaises(Exception) as ctx:
            Client(self.base).get("/api/drop")
        self.assertEqual(ctx.exception.code, 3)

    def test_usage_error_is_json_on_stderr(self):
        code, _, err = call("project")
        self.assertEqual(code, 2)
        self.assertFalse(json.loads(err)["ok"])

    def test_connect_error_reports_mode(self):
        _, _, err = call("--base-url", "http://127.0.0.1:9", "doctor")
        self.assertEqual(json.loads(err)["mode"], "local")


if __name__ == "__main__":
    unittest.main()
