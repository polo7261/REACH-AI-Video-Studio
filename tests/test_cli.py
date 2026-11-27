"""reach-video CLI 測試：以本機 mock HTTP server，不連真實 Provider。"""
import io
import json
import os
import threading
import unittest
from unittest import mock
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer

from reach_cli.main import main

SECRET = "sk-super-secret"
CONFIG = {
    "providers": [
        {"id": "aliyun", "kind": "text", "scope": "cloud", "key_state": "missing", "models": ["q"]},
        {"id": "local-comfy", "kind": "image", "scope": "local", "key_state": "optional", "models": ["flux2-dev"]},
    ],
    "routing": {},
    "server_time": "t",
}
SEEN = []


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        SEEN.append((self.command, self.path, self.headers.get("Authorization")))
        if self.path == "/api/config":
            self._send(200, CONFIG)
        elif self.path == "/api/projects":
            self._send(200, {"projects": [{"id": "a" * 10}], "jobs": []})
        elif self.path == "/api/jobs/" + "b" * 12:
            self._send(200, {"job": {"state": "running"}})
        elif self.path == "/api/boom":
            self._send(500, {"error": "x"})
        else:
            self._send(404, {"error": "找不到專案"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        SEEN.append((self.command, self.path, json.loads(self.rfile.read(n))))
        self._send(200, {"plan": {"id": "c" * 10}})


def run(base, *argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(["--base-url", base, *argv])
    return code, out.getvalue(), err.getvalue()


class CliTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        SEEN.clear()

    def test_doctor_reports_missing_keys(self):
        code, out, _ = run(self.base, "doctor")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["data"]["providers_missing_key"], ["aliyun"])

    def test_project_list(self):
        code, out, _ = run(self.base, "project", "list")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["data"]["projects"][0]["id"], "a" * 10)

    def test_project_get_not_found_exit_4(self):
        code, _, err = run(self.base, "project", "get", "d" * 10)
        self.assertEqual(code, 4)
        self.assertFalse(json.loads(err)["ok"])

    def test_invalid_id_is_usage_error_without_request(self):
        code, _, err = run(self.base, "project", "get", "../etc")
        self.assertEqual(code, 2)
        self.assertEqual(SEEN, [])
        self.assertIn("格式", err)

    def test_create_dry_run_sends_nothing(self):
        code, out, _ = run(self.base, "project", "create", "--idea", "x", "--dry-run")
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["data"]["dry_run"])
        self.assertEqual(SEEN, [])

    def test_create_posts_body(self):
        code, _, _ = run(self.base, "project", "create", "--idea", "雨夜追逐", "--duration", "30")
        self.assertEqual(code, 0)
        self.assertEqual(SEEN[0][2]["idea"], "雨夜追逐")
        self.assertEqual(SEEN[0][2]["duration"], 30)

    def test_empty_idea_rejected(self):
        self.assertEqual(run(self.base, "project", "create", "--idea", "  ")[0], 2)

    def test_model_list_filters_provider(self):
        _, out, _ = run(self.base, "model", "list", "--provider", "local-comfy")
        self.assertEqual([p["provider"] for p in json.loads(out)["data"]["providers"]], ["local-comfy"])

    def test_job_get(self):
        code, out, _ = run(self.base, "job", "get", "b" * 12)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["data"]["job"]["state"], "running")

    def test_connection_refused_exit_3(self):
        self.assertEqual(run("http://127.0.0.1:9", "doctor")[0], 3)

    def test_token_sent_but_never_printed(self):
        with mock.patch.dict(os.environ, {"REACH_TOKEN": SECRET}):
            _, out, err = run(self.base, "doctor")
        self.assertEqual(SEEN[0][2], f"Bearer {SECRET}")
        self.assertNotIn(SECRET, out + err)

    def test_missing_subcommand_exit_2(self):
        self.assertEqual(run(self.base, "project")[0], 2)


class ProfileTest(unittest.TestCase):
    def setUp(self):
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(
            os.environ, {"REACH_CLI_CONFIG": os.path.join(self.tmp.name, "c.json")}, clear=False
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)
        for k in ("REACH_BASE_URL", "REACH_PROFILE"):
            os.environ.pop(k, None)

    def call(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_add_list_use_and_mode_detection(self):
        self.assertEqual(self.call("profile", "add", "office", "--url", "http://10.0.0.5:35350")[0], 0)
        self.assertEqual(self.call("profile", "add", "me", "--url", "http://127.0.0.1:35350")[0], 0)
        rows = {r["profile"]: r for r in json.loads(self.call("profile", "list")[1])["data"]["profiles"]}
        self.assertEqual((rows["office"]["mode"], rows["me"]["mode"]), ("server", "local"))
        self.assertTrue(rows["office"]["active"])
        self.assertEqual(self.call("profile", "use", "me")[0], 0)

    def test_token_value_rejected_as_env_name(self):
        code, _, err = self.call("profile", "add", "x", "--url", "http://h:1", "--token-env", "sk-abc")
        self.assertEqual(code, 2)
        self.assertNotIn("sk-abc", open(os.environ["REACH_CLI_CONFIG"]).read() if os.path.exists(os.environ["REACH_CLI_CONFIG"]) else "")

    def test_unknown_profile_exit_2(self):
        self.assertEqual(self.call("--profile", "nope", "doctor")[0], 2)

    def test_connect_failure_hint_depends_on_mode(self):
        _, _, err = self.call("--base-url", "http://127.0.0.1:9", "doctor")
        self.assertIn("start.command", json.loads(err)["hint"])
        _, _, err = self.call("--base-url", "http://203.0.113.1:9", "--timeout", "1", "doctor")
        self.assertIn("Server", json.loads(err)["hint"])

    def test_active_profile_is_used_without_flags(self):
        self.call("profile", "add", "office", "--url", "http://127.0.0.1:9", "--token-env", "OFFICE_TOK")
        _, _, err = self.call("doctor")
        self.assertIn("start.command", json.loads(err)["hint"])


if __name__ == "__main__":
    unittest.main()
