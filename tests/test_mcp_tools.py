"""M2-9/M2b 驗收：MCP P0 工具（MCP_SERVER.md §8、MCP_TOOL_CONTRACT.md §2/§5）。

- 靜態檢查：reach_mcp 不得 import store／providers（無 DB 也跑）
- SDK 官方 client（streamable_http + ClientSession，ASGI transport）：
  tools/list、director_create_project、director_import_package（同 Idempotency-Key 重送不重複）、
  scope 不足 → isError forbidden_scope、非成員 → not_found、ToolCall＋audit_logs 稽核。
"""
import ast
import asyncio
import json
import os
import unittest
from pathlib import Path
from unittest import mock

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
H = {}
PW = "correct-horse-battery"


def _tmp_data():
    import tempfile

    d = Path(tempfile.mkdtemp(prefix="reach-mcp-"))
    for sub in ("projects", "jobs", "media", "director"):
        (d / sub).mkdir()
    return d


class StaticBoundaryTest(unittest.TestCase):
    """MCP_SERVER.md §8：MCP 套件無法 import store/providers（靜態檢查）。"""

    def test_static_no_forbidden_imports(self):
        root = Path(__file__).resolve().parent.parent / "reach_mcp"
        banned = {"store", "providers"}
        hits = []
        for py in sorted(root.glob("*.py")):
            tree = ast.parse(py.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for a in node.names:
                        top = a.name.split(".")[0]
                        if top in banned or a.name.startswith("reach_video.store") \
                                or a.name.startswith("reach_video.providers"):
                            hits.append(f"{py.name}:{node.lineno} import {a.name}")
                elif isinstance(node, ast.ImportFrom):
                    mod = node.module or ""
                    top = mod.split(".")[0]
                    if top in banned or mod.startswith("reach_video.store") \
                            or mod.startswith("reach_video.providers"):
                        hits.append(f"{py.name}:{node.lineno} from {mod}")
        self.assertEqual(hits, [])


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class McpToolsSdkTest(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        import serve_asgi

        cls.serve = serve_asgi
        cls._data = _tmp_data()
        cls._env = mock.patch.dict(os.environ, {
            "DATABASE_URL": TEST_URL, "APP_ENV": "production",
            "REACH_DATA_DIR": str(cls._data), "PAT_ENABLED": "true",
        })
        cls._env.start()
        from reach_video.iam import db
        import app as appmod
        from reach_video import store
        from reach_video.services import idempotency as svc_idem

        cls.db = db
        cls.appmod = appmod
        cls.service = __import__("reach_video.iam.service", fromlist=["x"])
        cls.tokens = __import__("reach_video.iam.tokens", fromlist=["x"])
        cls._paths = mock.patch.multiple(appmod, DATA=cls._data, PROJECTS=cls._data / "projects")
        cls._paths.start()
        cls._store_paths = mock.patch.multiple(
            store, PROJECTS=cls._data / "projects", JOBS=cls._data / "jobs",
            MEDIA=cls._data / "media", DIRECTOR=cls._data / "director")
        cls._store_paths.start()
        # idempotency 的 IDEM_ROOT 於 import 時綁定 DATA——同手法 patch（不得寫入正式 data/）
        (cls._data / "idempotency").mkdir()
        cls._idem_paths = mock.patch.object(svc_idem, "IDEM_ROOT", cls._data / "idempotency")
        cls._idem_paths.start()
        db.migrate()

    @classmethod
    def tearDownClass(cls):
        cls._idem_paths.stop()
        cls._store_paths.stop()
        cls._paths.stop()
        cls._env.stop()

    def setUp(self):
        with self.db.tx() as cur:
            cur.execute("TRUNCATE users, invitations, audit_logs, access_tokens RESTART IDENTITY CASCADE")
        for sub in ("projects", "jobs", "director"):
            for p in (self._data / sub).glob("*.json"):
                p.unlink()
        self.a = self.service.bootstrap_owner("a@example.com", PW)
        inv = self.service.create_invitation(self.a | {"system_role": "owner"}, "b@example.com", "member")
        self.b = self.service.redeem(inv["token"], PW)
        self.pt_a, _ = self.tokens.create_pat(self.a["id"], name="mcp",
                                              scopes=["director:read", "director:write",
                                                      "skill:read", "model:read"],
                                              audience="reach:mcp")
        self.pt_ro, _ = self.tokens.create_pat(self.a["id"], name="mcp-ro",
                                               scopes=["director:read"], audience="reach:mcp")
        import threading

        import uvicorn

        self.root = self.serve.build_root()  # 每 test 新 session manager（不可重入 run()）
        self._port = self._next_port()
        config = uvicorn.Config(self.root, host="127.0.0.1", port=self._port, log_level="error")
        server = uvicorn.Server(config)
        self._thread = threading.Thread(target=server.run, daemon=True)
        self._thread.start()
        for _ in range(100):
            import socket
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", self._port)) == 0:
                    break
            import time
            time.sleep(0.05)

    _port_counter = [35460]

    @classmethod
    def _next_port(cls):
        cls._port_counter[0] += 1
        return cls._port_counter[0]

    async def asyncTearDown(self):
        self._thread.join(timeout=5)

    async def _call(self, token, name, arguments):
        """SDK client 完整 round-trip：uvicorn thread → streamable_http_client → ClientSession → call_tool。"""
        import httpx2
        from mcp.client.session import ClientSession
        from mcp.client.streamable_http import streamable_http_client

        http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"})
        try:
            async with streamable_http_client(f"http://127.0.0.1:{self._port}/mcp", http_client=http) as streams:
                async with ClientSession(streams[0], streams[1]) as session:
                    await session.initialize()
                    return await session.call_tool(name, arguments)
        finally:
            await http.aclose()

    async def test_tools_list_has_p0(self):
        import httpx2
        from mcp.client.session import ClientSession
        from mcp.client.streamable_http import streamable_http_client

        http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {self.pt_a}"})
        try:
            async with streamable_http_client(f"http://127.0.0.1:{self._port}/mcp", http_client=http) as streams:
                async with ClientSession(streams[0], streams[1]) as session:
                    await session.initialize()
                    tools = await session.list_tools()
        finally:
            await http.aclose()
        names = {tl.name for tl in tools.tools}
        for need in ("director_create_project", "director_list_projects", "director_get_project",
                     "director_import_markdown", "director_import_package", "director_get_sources",
                     "director_update_script", "director_update_shots", "director_set_characters",
                     "director_set_scenes", "director_set_style", "director_attach_skill",
                     "director_get_artifacts", "skill_list", "skill_read", "model_list",
                     "model_capabilities"):
            self.assertIn(need, names)
            schema = next(tl for tl in tools.tools if tl.name == need).input_schema
            self.assertIn("properties", schema, need)

    async def test_create_and_get_project(self):
        r = await self._call(self.pt_a, "director_create_project", {"title": "MCP 建的專案"})
        self.assertFalse(r.is_error, r.content)
        pid = r.structured_content["project_id"]
        self.assertTrue(pid.startswith("dp_"))
        r2 = await self._call(self.pt_a, "director_get_project", {"project_id": pid})
        self.assertFalse(r2.is_error)
        self.assertEqual(r2.structured_content["project_id"], pid)
        self.assertIn("entity_counts", r2.structured_content)

    async def test_import_package_idempotent(self):
        package = {"manifest": {"schema_version": "1.0.0", "title": "MCP 匯入",
                                "created_at": "2026-12-01T00:00:00+00:00",
                                "package_id": "pkg-mcp-e2e"},
                   "source_documents": [{"source_id": "src_mcp00000001", "filename": "script.md",
                                         "content": "# 劇本"}],
                   "shots": [], "characters": [], "scenes": []}
        r1 = await self._call(self.pt_a, "director_import_package", {"package": package})
        self.assertFalse(r1.is_error, r1.content)
        r2 = await self._call(self.pt_a, "director_import_package", {"package": package})
        self.assertFalse(r2.is_error, r2.content)
        dp_id = r1.structured_content.get("project_id") or r2.structured_content.get("project_id")
        # 兩次匯入只產生一個專案（同 package_id 冪等）
        from reach_video.services import director as svc

        with self.appmod.app.app_context():
            pass
        rows = list(Path(self._data / "director").glob("dp_*.json"))
        self.assertEqual(len(rows), 1, [p.name for p in rows])

    async def test_scope_enforced_and_not_found(self):
        r = await self._call(self.pt_ro, "director_create_project", {"title": "X"})
        self.assertTrue(r.is_error)
        self.assertEqual(r.structured_content["error"]["code"], "forbidden_scope")
        # 非成員（B 的 PAT 打 A 的專案）：A 建專案 → B 拿不到
        ra = await self._call(self.pt_a, "director_create_project", {"title": "A 的"})
        pid = ra.structured_content["project_id"]
        pt_b, _ = self.tokens.create_pat(self.b["id"], name="bmcp",
                                         scopes=["director:read", "director:write"], audience="reach:mcp")
        r2 = await self._call(pt_b, "director_get_project", {"project_id": pid})
        self.assertTrue(r2.is_error)
        self.assertEqual(r2.structured_content["error"]["code"], "not_found")

    async def test_toolcall_audited(self):
        await self._call(self.pt_a, "director_create_project", {"title": "稽核"})
        with self.db.tx() as cur:
            cur.execute("SELECT tool, args_sha256, args_size, result_status FROM tool_calls "
                        "ORDER BY id DESC LIMIT 1")
            row = cur.fetchone()
            cur.execute("SELECT detail FROM audit_logs WHERE action='mcp.tool_call' "
                        "ORDER BY id DESC LIMIT 1")
            detail = cur.fetchone()
        self.assertEqual(row["tool"], "director_create_project")
        self.assertEqual(len(row["args_sha256"]), 64)
        self.assertGreater(row["args_size"], 0)
        self.assertEqual(row["result_status"], "done")
        self.assertIn("args_sha256", detail["detail"])
        blob = json.dumps(detail["detail"])
        self.assertNotIn("稽核", blob)  # 參數全文不入稽核


if __name__ == "__main__":
    unittest.main()


class R2Auth02PatDisabledTest(unittest.TestCase):
    """r2 AUTH-02：PAT_ENABLED=false → /mcp middleware 一律 401（不查 resolve）。"""

    def test_mcp_gate_respects_pat_enabled(self):
        from reach_mcp.server import McpAuthMiddleware
        from reach_video.iam import tokens as iam_tokens

        entered = []

        async def endpoint(scope, receive, send):
            entered.append(scope)

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        sent = []

        async def send(message):
            sent.append(message)

        mw = McpAuthMiddleware(endpoint)
        scope = {"type": "http", "method": "POST", "path": "/mcp",
                 "headers": [(b"authorization", b"Bearer some-token")]}
        with mock.patch.dict(os.environ, {"PAT_ENABLED": "false"}), \
                mock.patch.object(iam_tokens, "resolve",
                                  side_effect=AssertionError("關閉時不得查 resolve")) as mresolve:
            asyncio.run(mw(scope, receive, send))
        self.assertEqual(sent[0]["status"], 401)
        self.assertEqual(entered, [])
        mresolve.assert_not_called()  # 開關集中：關閉時連 resolve 都不查


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class R2Auth03IdemReplayReauthzTest(McpToolsSdkTest):
    """r2 AUTH-03（§5.1）：冪等快取命中回傳前須重驗即時授權（成員資格移除 → 404）。"""

    async def test_replay_after_membership_removed(self):
        shared = "w_r2a03shared"
        with self.db.tx() as cur:
            cur.execute("INSERT INTO workspaces (id,name,type,created_by) VALUES (%s,'R2 Shared','team',%s) "
                        "ON CONFLICT (id) DO NOTHING", (shared, self.b["id"]))
            cur.execute("INSERT INTO workspace_members (workspace_id,user_id,role) VALUES (%s,%s,'owner') "
                        "ON CONFLICT DO NOTHING", (shared, self.b["id"]))
        pt, _ = self.tokens.create_pat(self.b["id"], name="idem",
                                       scopes=["director:read", "director:write"],
                                       workspace_ids=[shared], audience="reach:mcp")
        r1 = await self._call(pt, "director_create_project",
                              {"title": "R2 冪等", "workspace_id": shared, "idempotency_key": "k-r2a03"})
        self.assertFalse(r1.is_error, r1.content)
        # 移除成員資格 → 同鍵重送不得再取得專案
        with self.db.tx() as cur:
            cur.execute("DELETE FROM workspace_members WHERE workspace_id=%s AND user_id=%s",
                        (shared, self.b["id"]))
        r2 = await self._call(pt, "director_create_project",
                              {"title": "R2 冪等", "workspace_id": shared, "idempotency_key": "k-r2a03"})
        self.assertTrue(r2.is_error, r2.content)
        self.assertEqual(r2.structured_content["error"]["code"], "not_found")
