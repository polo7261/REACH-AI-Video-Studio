"""M2-8/M2-10：serve_asgi（Starlette root：/mcp、/.well-known、/ → a2wsgi Flask）。

不啟真 server；以 httpx ASGITransport 直接打 root app（lifespan 由測試驅動）。
"""
import importlib
import os
import unittest
from unittest import mock

import httpx

LIFESPAN = None


def _tmp_data():
    import tempfile
    from pathlib import Path

    d = Path(tempfile.mkdtemp(prefix="reach-asgi-"))
    for sub in ("projects", "jobs", "media", "director"):
        (d / sub).mkdir()
    return d


@unittest.skipUnless(os.environ.get("APP_ENV") != "skip", "asgi root 測試")
class AsgiRootTest(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls._data = _tmp_data()
        cls._env = mock.patch.dict(os.environ, {
            "APP_ENV": "development", "REACH_DATA_DIR": str(cls._data),
            "REACH_BASE_URL": "http://127.0.0.1:35353",
        })
        cls._env.start()
        cls.serve = importlib.import_module("serve_asgi")

    @classmethod
    def tearDownClass(cls):
        cls._env.stop()

    async def asyncSetUp(self):
        self._lifespan = httpx.ASGITransport(app=self.serve.root)
        self.c = httpx.AsyncClient(transport=self._lifespan, base_url="http://127.0.0.1:35353")

    async def asyncTearDown(self):
        await self.c.aclose()

    async def test_flask_served_via_wsgi(self):
        r = await self.c.get("/")
        self.assertEqual(r.status_code, 200, r.text[:200])

    async def test_mcp_unauthorized_401_with_metadata(self):
        r = await self.c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        self.assertEqual(r.status_code, 401)
        www = r.headers.get("WWW-Authenticate", "")
        self.assertIn("Bearer", www)
        self.assertIn("resource_metadata=", www)
        self.assertIn("/.well-known/oauth-protected-resource", www)

    async def test_protected_resource_metadata(self):
        r = await self.c.get("/.well-known/oauth-protected-resource")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertIn("resource", body)
        self.assertTrue(body["scopes_supported"])
        self.assertIn("header", body["bearer_methods_supported"])

    async def test_mcp_rejects_bad_token(self):
        r = await self.c.post("/mcp", headers={"Authorization": "Bearer wrong"},
                              json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        self.assertEqual(r.status_code, 401)

    async def test_mcp_rejects_foreign_origin(self):
        r = await self.c.post("/mcp", headers={"Origin": "https://evil.example",
                                               "Authorization": "Bearer wrong"},
                              json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        self.assertEqual(r.status_code, 403)


if __name__ == "__main__":
    unittest.main()
