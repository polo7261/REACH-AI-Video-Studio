"""Phase 3：canvas / node / edge 與 DAG 純函式測試（mock server，不連真實 Provider）。"""
import io
import json
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer

from reach_cli import dag
from reach_cli.main import main

PID = "a" * 10
STATE = {}
PUTS = []


def fresh():
    STATE["canvas"] = {"nodes": [{"id": "N1", "kind": "text"}, {"id": "N2", "kind": "image"}, {"id": "N3", "kind": "video"}],
                       "edges": [{"from": "N1", "to": "N2"}, {"from": "N2", "to": "N3"}],
                       "viewport": {"x": 0, "y": 0, "k": 1}}
    PUTS.clear()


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
        if self.path == f"/api/projects/{PID}/canvas":
            self._send(200, {"canvas": STATE["canvas"]})
        else:
            self._send(404, {"error": "找不到專案"})

    def do_PUT(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        PUTS.append(body)
        STATE["canvas"] = body
        self._send(200, {"canvas": body})


def run(base, *argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(["--base-url", base, *argv])
    return code, out.getvalue(), err.getvalue()


class DagTest(unittest.TestCase):
    def test_cycle_detected(self):
        nodes = [{"id": "N1"}, {"id": "N2"}, {"id": "N3"}]
        self.assertEqual(dag.find_cycle(nodes, [{"from": "N1", "to": "N2"}, {"from": "N2", "to": "N1"}]), ["N1", "N2"])
        self.assertIsNone(dag.find_cycle(nodes, [{"from": "N1", "to": "N2"}]))

    def test_validate_reports_problems(self):
        canvas = {"nodes": [{"id": "N1", "kind": "x"}], "edges": [{"from": "N1", "to": "N9"}]}
        text = " ".join(dag.validate(canvas))
        self.assertIn("kind", text)
        self.assertIn("不存在", text)

    def test_layout_layers_left_to_right_without_mutating_input(self):
        canvas = {"nodes": [{"id": "N1", "x": 5}, {"id": "N2"}], "edges": [{"from": "N1", "to": "N2"}]}
        out = dag.auto_layout(canvas)
        self.assertLess(out["nodes"][0]["x"], out["nodes"][1]["x"])
        self.assertEqual(canvas["nodes"][0]["x"], 5)

    def test_next_node_id(self):
        self.assertEqual(dag.next_node_id([{"id": "N1"}, {"id": "N7"}]), "N8")


class CanvasCliTest(unittest.TestCase):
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
        fresh()

    def test_edge_add_cycle_rejected_without_put(self):
        code, _, err = run(self.base, "edge", "add", PID, "N3", "N1")
        self.assertEqual(code, 2)
        self.assertIn("環", err)
        self.assertEqual(PUTS, [])

    def test_edge_add_dry_run_does_not_put(self):
        code, out, _ = run(self.base, "edge", "add", PID, "N1", "N3", "--dry-run")
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["data"]["dry_run"])
        self.assertEqual(PUTS, [])

    def test_edge_add_puts(self):
        self.assertEqual(run(self.base, "edge", "add", PID, "N1", "N3")[0], 0)
        self.assertIn({"from": "N1", "to": "N3"}, PUTS[0]["edges"])

    def test_node_add_assigns_next_id(self):
        code, out, _ = run(self.base, "node", "add", PID, "--kind", "audio", "--prompt", "旁白")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["data"]["node_id"], "N4")

    def test_node_add_bad_kind_exit_2(self):
        self.assertEqual(run(self.base, "node", "add", PID, "--kind", "bogus")[0], 2)

    def test_node_remove_drops_edges(self):
        self.assertEqual(run(self.base, "node", "remove", PID, "N2")[0], 0)
        self.assertEqual(PUTS[0]["edges"], [])
        self.assertEqual(run(self.base, "node", "remove", PID, "N9")[0], 4)

    def test_validate_flags_existing_cycle(self):
        STATE["canvas"]["edges"].append({"from": "N3", "to": "N1"})
        _, out, _ = run(self.base, "canvas", "validate", PID)
        data = json.loads(out)["data"]
        self.assertFalse(data["valid"])

    def test_layout_puts_new_positions(self):
        self.assertEqual(run(self.base, "canvas", "layout", PID)[0], 0)
        xs = [n["x"] for n in PUTS[0]["nodes"]]
        self.assertEqual(xs, sorted(xs))

    def test_invalid_node_id_is_usage_error(self):
        self.assertEqual(run(self.base, "edge", "add", PID, "x", "N1")[0], 2)

    def test_concurrent_modification_aborts(self):
        orig = Handler.do_GET
        calls = {"n": 0}

        def racing(self):
            calls["n"] += 1
            if calls["n"] == 2:
                STATE["canvas"]["nodes"].append({"id": "N9", "kind": "text"})
            orig(self)

        Handler.do_GET = racing
        try:
            code, _, err = run(self.base, "edge", "add", PID, "N1", "N3")
        finally:
            Handler.do_GET = orig
        self.assertEqual(code, 1)
        self.assertIn("被他人修改", err)
        self.assertEqual(PUTS, [])


if __name__ == "__main__":
    unittest.main()
